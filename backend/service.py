"""
Service layer for Brigade Classical Harmony harmonization requests.
Encapsulates plan generation, DD filtering, Viterbi optimization, candidate selection,
scoring, MusicXML/ASCII formatting, and structured error reporting.
"""

from __future__ import annotations

import copy
import json
import logging
import threading
import time
from collections import OrderedDict
from typing import Any

from src.harmony.core.types import Key, TimeSignature
from src.harmony.analysis import analyze_melody
from src.harmony.orchestration import _ShadowOrchestrator
from src.harmony.syntax.grammar import HarmonicGrammar, is_secondary_dominant
from src.harmony.solver.viterbi import ViterbiSolver
from src.harmony.rules.engine import RuleEngine
from src.harmony.pipeline import Harmonizer
from src.harmony.export.ascii import format_ascii_score
from backend.exporters import build_colored_musicxml

logger = logging.getLogger(__name__)

# Request-level cache for idempotent repeated requests.
# Bounded LRU + TTL: the service runs inside a long-lived desktop process, so an
# unbounded cache of full MusicXML payloads is a memory leak (audit M2).
CACHE_MAX_ENTRIES = 128
CACHE_TTL_SEC = 300.0

# Hard time budget for the fast-path plan evaluation loop. NOT client-configurable:
# HarmonizeRequest has no timeout field (pydantic drops unknown keys), and the old
# data.get("timeout_sec", 4.0) was dead code always yielding 4.0 (audit finding).
# Per-request tuning belongs to the separate performance wave.
HARMONIZE_TIMEOUT_SEC = 4.0

# Entries are (stored_at_monotonic, payload); OrderedDict gives O(1) LRU order.
_SERVICE_REQUEST_CACHE: OrderedDict[tuple, tuple[float, dict[str, Any]]] = OrderedDict()
_SERVICE_CACHE_LOCK = threading.Lock()


def _cache_lookup(key: tuple) -> dict[str, Any] | None:
    """Returns a deep copy of a live cache entry; None on miss or TTL expiry."""
    with _SERVICE_CACHE_LOCK:
        item = _SERVICE_REQUEST_CACHE.get(key)
        if item is None:
            return None
        stored_at, payload = item
        if time.monotonic() - stored_at > CACHE_TTL_SEC:
            del _SERVICE_REQUEST_CACHE[key]
            return None
        _SERVICE_REQUEST_CACHE.move_to_end(key)
        return copy.deepcopy(payload)


def _cache_store(key: tuple, payload: dict[str, Any]) -> None:
    """Stores a deep copy of the payload, evicting the LRU tail beyond capacity."""
    with _SERVICE_CACHE_LOCK:
        _SERVICE_REQUEST_CACHE[key] = (time.monotonic(), copy.deepcopy(payload))
        _SERVICE_REQUEST_CACHE.move_to_end(key)
        while len(_SERVICE_REQUEST_CACHE) > CACHE_MAX_ENTRIES:
            _SERVICE_REQUEST_CACHE.popitem(last=False)


def clear_service_cache() -> None:
    """Flushes the service-level request cache."""
    with _SERVICE_CACHE_LOCK:
        _SERVICE_REQUEST_CACHE.clear()


def select_top_candidates(solutions: list[dict[str, Any]], k: int = 3) -> list[dict[str, Any]]:
    """
    Stably selects the top-k candidate solutions with the lowest total cost.
    Updates the 1-based rank on each selected candidate.
    """
    sorted_solutions = sorted(solutions, key=lambda s: s.get("cost", 0.0))[:k]
    for idx, s in enumerate(sorted_solutions, start=1):
        s["rank"] = idx
    return sorted_solutions


class HarmonizationService:
    """
    Authoritative Harmonization Application Service.
    Orchestrates macro syntax synthesis and micro voice-leading search.
    """

    def __init__(
        self,
        rule_engine: RuleEngine | None = None,
        solver: ViterbiSolver | None = None,
    ) -> None:
        self.rule_engine = rule_engine or RuleEngine()
        self._injected_solver = solver
        self.solver = solver or ViterbiSolver(rule_engine=self.rule_engine)
        self.harmonizer = Harmonizer(rule_engine=self.rule_engine, solver=self.solver)
        self._shadow: _ShadowOrchestrator | None = None

    def _replanning_candidates(
        self,
        parsed_key: Key,
        melody_raw: list[dict[str, Any]],
        time_sig: TimeSignature,
        durations_list: list[str],
        max_plans: int,
        allow_extended_ranges: bool,
        allow_adjacent_unisons: bool = False,
        relax_hard_gates: bool = False,
    ) -> list[dict[str, Any]]:
        """Bounded-replanning fallback.

        The fast path walks pre-generated plans one by one; the core engine owns
        macro/micro replanning and can synthesize plans itself when the grammar
        produced none (chromatic NCT lines, minor-key S6 dead ends, ...).

        Note: the raw melody is forwarded unchanged (is_downbeat=None when the
        client omitted the flag) so the core can decide metric placement itself.
        """
        try:
            fallback = self.harmonizer.harmonize(
                melody=melody_raw,
                key=parsed_key,
                time_signature=str(time_sig),
                max_plans=max_plans,
                allow_extended_ranges=allow_extended_ranges,
                allow_replanning=True,
                allow_adjacent_unisons=allow_adjacent_unisons,
                relax_hard_gates=relax_hard_gates,
            )
        except TypeError:
            return []
        if fallback is None or not fallback.is_success:
            return []

        candidates: list[dict[str, Any]] = []
        for sol in fallback.solutions:
            chords_list = [c.function for c in sol.chords]
            voicings_list = [
                {"soprano": v.s, "alto": v.a, "tenor": v.t, "bass": v.b}
                for v in sol.voicings
            ]
            ascii_text = format_ascii_score(
                voicings=sol.voicings,
                chords=sol.chords,
                key=f"{parsed_key.tonic} {parsed_key.mode}",
            )
            colored_xml = build_colored_musicxml(
                voicings=sol.voicings,
                chords=sol.chords,
                key=parsed_key,
                title="",
                durations=durations_list,
                time_signature=str(time_sig),
            )
            cand_dict = {
                "id": f"cand_{len(candidates) + 1}",
                "rank": len(candidates) + 1,
                "cost": round(sol.cost, 2),
                "chords": chords_list,
                "progression_preview": " → ".join(chords_list),
                "description": (
                    "Полная каденция (replanning)"
                    if "K64" in chords_list
                    else "Автентический оборот (replanning)"
                ),
                "time_signature": str(time_sig),
                "durations": durations_list,
                "voicings": voicings_list,
                "musicxml": colored_xml,
                "ascii_score": ascii_text,
            }
            if relax_hard_gates:
                cand_dict["relaxed_violations"] = list(sol.relaxed_rule_ids)
            candidates.append(cand_dict)
        return candidates

    def harmonize(self, req):
        """Default application route: analysis, functions, notes and feedback."""
        if self._shadow is not None:
            return self._legacy_harmonize(req)
        return self._three_module_response(req)

    def _three_module_response(self, req):
        start = time.perf_counter()
        data = req.model_dump() if hasattr(req, "model_dump") else dict(req)
        melody = data.get("melody", [])
        if not melody:
            return self._legacy_harmonize(req)
        key_data = data.get("key", {})
        key = (Key(key_data.get("tonic", "C"), key_data.get("mode", "Major")) if isinstance(key_data, dict)
               else Key(getattr(key_data, "tonic", "C"), getattr(key_data, "mode", "Major")))
        ts = TimeSignature.parse(data.get("time_signature", "4/4"))
        cache_key = ("three-modules-v1", json.dumps(data, sort_keys=True, default=str))
        cached = _cache_lookup(cache_key)
        if cached is not None:
            cached["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
            return cached
        request_harmonizer = Harmonizer(rule_engine=self.rule_engine, solver=self._injected_solver)
        result = request_harmonizer.harmonize(
            melody, key, time_signature=ts, max_plans=data.get("max_plans", 50),
            allow_extended_ranges=data.get("allow_extended_ranges", False),
            allow_replanning=True,
            allow_adjacent_unisons=data.get("allow_adjacent_unisons", False),
            relax_hard_gates=data.get("relax_hard_gates", False),
            allow_secondary_dominants=data.get("allow_secondary_dominants", True),
            deadline=start + HARMONIZE_TIMEOUT_SEC, profile="rest")
        candidates = []
        for i, sol in enumerate(result.solutions, 1):
            chords = [c.function for c in sol.chords]
            candidate = {
                "id": f"cand_{i}", "rank": i, "cost": round(sol.cost, 2),
                "chords": chords, "progression_preview": " → ".join(chords),
                "description": "Гармонизация в трёх модулях", "time_signature": str(ts),
                "durations": sol.durations,
                "voicings": [{"soprano": v.s, "alto": v.a, "tenor": v.t, "bass": v.b} for v in sol.voicings],
                "musicxml": build_colored_musicxml(sol.voicings, sol.chords, key, title="", durations=sol.durations, time_signature=str(ts)),
                "ascii_score": sol.ascii_score,
            }
            if result.had_relaxed_violations:
                candidate["relaxed_violations"] = sol.relaxed_rule_ids
            candidates.append(candidate)
        error = None
        if not candidates:
            histogram = {}
            for diag in result.diagnostics:
                for rid, count in diag.get("blocking_rules", {}).items():
                    histogram[rid] = histogram.get(rid, 0) + count
            error = {"code": "NO_FEASIBLE_PLAN", "message": result.message,
                     "diagnostics": result.diagnostics, "dominant_blockers": histogram,
                     "hint": "Проверьте мелодию и разметку фраз."}
            if histogram and not data.get("relax_hard_gates"):
                error["relax_suggestion"] = True
        if not candidates and result.search_status == "secondary_dominants_disabled":
            error["code"] = "SECONDARY_DOMINANTS_DISABLED"
            result.message = "Без побочных доминант невозможно гармонизовать заданную мелодию."
            error["message"] = result.message
        response = {
            "is_success": bool(candidates), "candidates": candidates,
            "best_candidate": candidates[0] if candidates else None,
            "message": result.message, "error": error,
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
            "analysis": result.analysis, "module_trace": result.module_trace,
            "search_status": result.search_status,
        }
        if data.get("relax_hard_gates") and (result.had_relaxed_violations or not candidates):
            response["relaxed"] = True
        if candidates:
            _cache_store(cache_key, response)
        return response

    def _legacy_harmonize(self, req: dict[str, Any] | Any) -> dict[str, Any]:
        """
        Executes complete harmonization workflow on request parameters.
        Returns unified JSON payload compliant with REST API schema.
        """
        t_start = time.perf_counter()

        # Handle pydantic model or plain dict
        if hasattr(req, "model_dump"):
            data = req.model_dump()
        elif hasattr(req, "dict"):
            data = req.dict()
        elif isinstance(req, dict):
            data = req
        else:
            data = dict(req)

        # Private marker (defect #8, log hygiene): a failing strict pass inside a
        # relax_hard_gates request is expected and will be followed by a relaxed
        # retry — its abort logs are demoted from WARNING to debug.
        is_strict_retry_of_relaxed = bool(data.get("_strict_retry_of_relaxed"))

        # relax_hard_gates is a last resort: a strictly legal plan always wins.
        # The fast path evaluates plans with the solver directly, so the strict
        # retry has to happen here as well (mirrors Harmonizer.harmonize).
        if data.get("relax_hard_gates"):
            strict_request = dict(data)
            strict_request["relax_hard_gates"] = False
            strict_request["_strict_retry_of_relaxed"] = True
            strict_result = self.harmonize(strict_request)
            if strict_result.get("is_success"):
                return strict_result

        melody_raw = data.get("melody", [])
        if not melody_raw:
            return {
                "is_success": False,
                "candidates": [],
                "best_candidate": None,
                "message": "Мелодия не может быть пустой.",
                "error": {
                    "code": "EMPTY_MELODY",
                    "message": "Мелодия не может быть пустой.",
                    "diagnostics": [],
                    "hint": "Предоставьте хотя бы одну ноту для гармонизации.",
                },
                "latency_ms": 0.0,
            }

        key_data = data.get("key", {})
        if isinstance(key_data, dict):
            tonic = key_data.get("tonic", "C")
            mode = key_data.get("mode", "Major")
        else:
            tonic = getattr(key_data, "tonic", "C")
            mode = getattr(key_data, "mode", "Major")

        parsed_key = Key(tonic=tonic, mode=mode)
        time_sig_raw = data.get("time_signature", "4/4")
        time_sig = TimeSignature.parse(time_sig_raw)
        allow_extended_ranges = bool(data.get("allow_extended_ranges", False))
        allow_secondary_dominants = bool(data.get("allow_secondary_dominants", True))
        max_plans = int(data.get("max_plans", 50))
        allow_adjacent_unisons = bool(data.get("allow_adjacent_unisons", False))
        relax_hard_gates = bool(data.get("relax_hard_gates", False))

        logger.info(
            "Harmonization request started: %d notes, key=%s, meter=%s, secondary_dominants=%s, max_plans=%d, allow_unisons=%s, relax_hard_gates=%s",
            len(melody_raw),
            parsed_key,
            time_sig,
            allow_secondary_dominants,
            max_plans,
            allow_adjacent_unisons,
            relax_hard_gates,
        )

        analysis = analyze_melody(melody_raw, time_sig, allow_extended_ranges, profile="rest")
        melody_dicts = analysis.melody
        durations_list = analysis.durations

        # Request-level cache lookup for identical parameters
        cache_key = (
            tuple((item["pitch"], item["duration"], item["is_downbeat"]) for item in melody_dicts),
            parsed_key.tonic,
            parsed_key.mode,
            str(time_sig),
            allow_extended_ranges,
            allow_secondary_dominants,
            max_plans,
            allow_adjacent_unisons,
            relax_hard_gates,
        )
        cached_resp = _cache_lookup(cache_key) if self._shadow is None else None
        if cached_resp is not None:
            cached_resp["latency_ms"] = round((time.perf_counter() - t_start) * 1000, 2)
            logger.info("Harmonization returned from request cache in %.2f ms", cached_resp["latency_ms"])
            return cached_resp

        # 1. Synthesize candidate functional plans
        if self._shadow is None:
            grammar = HarmonicGrammar(key=parsed_key)
            all_plans = grammar.generate_plans(melody=melody_dicts, key=parsed_key, max_plans=max_plans)
        else:
            all_plans = [
                list(plan.chords)
                for plan in self._shadow.plans(analysis, parsed_key, max_plans=max_plans)
            ]

        # Filter secondary dominants if disallowed
        if not allow_secondary_dominants:
            filtered_plans = []
            for plan in all_plans:
                fns = [c.function for c in plan]
                if not any(is_secondary_dominant(f) for f in fns):
                    filtered_plans.append(plan)
            plans_to_try = filtered_plans
            if not plans_to_try:
                latency = round((time.perf_counter() - t_start) * 1000, 2)
                logger.warning(
                    "Harmonization aborted in %.2f ms: SECONDARY_DOMINANTS_DISABLED (all %d plans contained DD)",
                    latency,
                    len(all_plans),
                )
                return {
                    "is_success": False,
                    "candidates": [],
                    "best_candidate": None,
                    "message": "Без побочных доминант невозможно гармонизовать заданную мелодию.",
                    "error": {
                        "code": "SECONDARY_DOMINANTS_DISABLED",
                        "message": "Без побочных доминант невозможно гармонизовать заданную мелодию.",
                        "diagnostics": [],
                        "hint": "Включите опцию allow_secondary_dominants=true или скорректируйте мелодию.",
                    },
                    "latency_ms": latency,
                }
        else:
            plans_to_try = all_plans

        if not plans_to_try:
            # The grammar may legitimately produce no plans (e.g. a chromatic NCT
            # line with an awkward cadence); the replanning engine can still
            # synthesize a functional plan from scratch.
            if allow_secondary_dominants:
                replanned = self._replanning_candidates(
                    parsed_key=parsed_key,
                    melody_raw=analysis.rest_fallback_melody,
                    time_sig=time_sig,
                    durations_list=durations_list,
                    max_plans=max_plans,
                    allow_extended_ranges=allow_extended_ranges,
                    allow_adjacent_unisons=allow_adjacent_unisons,
                    relax_hard_gates=relax_hard_gates,
                )
                if replanned:
                    replanned = select_top_candidates(replanned, k=3)
                    for idx, s in enumerate(replanned, start=1):
                        s["id"] = f"cand_{idx}"
                    latency = round((time.perf_counter() - t_start) * 1000, 2)
                    logger.info(
                        "Harmonization rescued by replanning in %.2f ms: %d candidates",
                        latency,
                        len(replanned),
                    )
                    resp = {
                        "is_success": True,
                        "candidates": replanned,
                        "best_candidate": replanned[0],
                        "message": f"Найдено {len(replanned)} математически оптимальных решений.",
                        "latency_ms": latency,
                        "error": None,
                    }
                    if relax_hard_gates:
                        resp["relaxed"] = True
                    return resp
            latency = round((time.perf_counter() - t_start) * 1000, 2)
            # Demoted to debug inside a strict retry of a relaxed request (defect #8):
            # the failure is expected there and a relaxed retry follows immediately.
            log_abort = logger.debug if is_strict_retry_of_relaxed else logger.warning
            log_abort("Harmonization aborted in %.2f ms: NO_PLANS generated by grammar", latency)
            return {
                "is_success": False,
                "candidates": [],
                "best_candidate": None,
                "message": "Не удалось синтезировать функциональные планы для данной мелодии.",
                "error": {
                    "code": "NO_PLANS",
                    "message": "Не удалось синтезировать функциональные планы для данной мелодии.",
                    "diagnostics": [],
                    "hint": "Проверьте тональность мелодии или диапазон нот.",
                },
                "latency_ms": latency,
            }

        # 2. Solve candidate plans via Viterbi
        solutions: list[dict[str, Any]] = []
        collected_diagnostics: list[dict[str, Any]] = []

        best_cost_seen = float("inf")
        stagnant_count = 0
        early_stop_threshold = 15 if len(melody_dicts) >= 16 else 0
        timeout_sec = HARMONIZE_TIMEOUT_SEC

        solve = self._shadow.solve if self._shadow is not None else self.solver.solve
        for plan_idx, plan in enumerate(plans_to_try):
            if time.perf_counter() - t_start > timeout_sec:
                if self._shadow is not None:
                    self._shadow.stop_reasons.append("deadline")
                logger.warning(
                    "Harmonization plan evaluation reached timeout limit (%.2fs) after %d/%d plans",
                    timeout_sec,
                    plan_idx,
                    len(plans_to_try),
                )
                break

            res = solve(
                melody=melody_dicts,
                chords=plan,
                key=parsed_key,
                allow_extended_ranges=allow_extended_ranges,
                allow_adjacent_unisons=allow_adjacent_unisons,
                relax_hard_gates=relax_hard_gates,
            )

            if res.is_success and res.voicings:
                if res.total_cost < best_cost_seen - 1e-4:
                    best_cost_seen = res.total_cost
                    stagnant_count = 0
                else:
                    stagnant_count += 1

                chords_list = [c.function for c in plan]
                voicings_list = [
                    {"soprano": v.s, "alto": v.a, "tenor": v.t, "bass": v.b}
                    for v in res.voicings
                ]
                ascii_text = format_ascii_score(
                    voicings=res.voicings,
                    chords=plan,
                    key=f"{parsed_key.tonic} {parsed_key.mode}",
                )
                colored_xml = build_colored_musicxml(
                    voicings=res.voicings,
                    chords=plan,
                    key=parsed_key,
                    title="",
                    durations=durations_list,
                    time_signature=str(time_sig),
                )

                progression_str = " → ".join(chords_list)
                cadence_type = "Полная каденция" if "K64" in chords_list else "Автентический оборот"
                if any("DD" in c for c in chords_list):
                    cadence_type += " (с двойной доминантой DD)"

                cand_dict = {
                    "id": f"cand_{len(solutions) + 1}",
                    "rank": len(solutions) + 1,
                    "cost": round(res.total_cost, 2),
                    "chords": chords_list,
                    "progression_preview": progression_str,
                    "description": cadence_type,
                    "time_signature": str(time_sig),
                    "durations": durations_list,
                    "voicings": voicings_list,
                    "musicxml": colored_xml,
                    "ascii_score": ascii_text,
                }
                if relax_hard_gates:
                    cand_dict["relaxed_violations"] = list(res.relaxed_rule_ids)
                solutions.append(cand_dict)
            else:
                if getattr(res, "diagnostics", None):
                    for d in res.diagnostics:
                        if isinstance(d, dict) and d not in collected_diagnostics:
                            collected_diagnostics.append(d)
                if len(solutions) >= 3:
                    stagnant_count += 1

            if early_stop_threshold > 0 and len(solutions) >= 3 and stagnant_count >= early_stop_threshold:
                if self._shadow is not None:
                    self._shadow.stop_reasons.append("stagnation")
                logger.info(
                    "Early stopping triggered at plan %d/%d (best cost: %.2f)",
                    plan_idx + 1,
                    len(plans_to_try),
                    best_cost_seen,
                )
                break

        # 2b. Bounded replanning fallback: the fast path above walks plans one by
        # one; the core engine owns macro/micro replanning for melodies whose
        # plans are all micro-infeasible (e.g. minor-key scales with S6 dead ends).
        if not solutions and allow_secondary_dominants:
            solutions.extend(
                self._replanning_candidates(
                    parsed_key=parsed_key,
                    melody_raw=analysis.rest_fallback_melody,
                    time_sig=time_sig,
                    durations_list=durations_list,
                    max_plans=max_plans,
                    allow_extended_ranges=allow_extended_ranges,
                    allow_adjacent_unisons=allow_adjacent_unisons,
                    relax_hard_gates=relax_hard_gates,
                )
            )

        solutions = select_top_candidates(solutions, k=3)
        for idx, s in enumerate(solutions, start=1):
            s["id"] = f"cand_{idx}"

        latency = round((time.perf_counter() - t_start) * 1000, 2)

        if not solutions:
            # Demoted to debug inside a strict retry of a relaxed request (defect #8).
            log_abort = logger.debug if is_strict_retry_of_relaxed else logger.warning
            log_abort(
                "Harmonization finished in %.2f ms with NO_FEASIBLE_PLAN across %d tested plans",
                latency,
                len(plans_to_try),
            )
            # Defect #8 (additive): aggregate per-step blocking hard-rule ids from the
            # solver diagnostics into a dominant-blocker histogram (count descending,
            # rule_id as tie-break). blocking_rules entries only ever come from
            # hard-gate prunes in the solver, so a non-empty histogram means hard
            # blockers dominate the failure.
            blocker_histogram: dict[str, int] = {}
            for diag in collected_diagnostics:
                blocking_rules = diag.get("blocking_rules") if isinstance(diag, dict) else None
                if not isinstance(blocking_rules, dict):
                    continue
                for rid, count in blocking_rules.items():
                    if isinstance(rid, str) and isinstance(count, int):
                        blocker_histogram[rid] = blocker_histogram.get(rid, 0) + count
            dominant_blockers = dict(
                sorted(blocker_histogram.items(), key=lambda item: (-item[1], item[0]))
            )
            error_payload: dict[str, Any] = {
                "code": "NO_FEASIBLE_PLAN",
                "message": "Все кандидаты отклонены жесткими правилами голосоведения.",
                "diagnostics": collected_diagnostics,
                "hint": "Проверьте мелодические ходы на запрещенные интервалы или включите расширенные диапазоны (allow_extended_ranges=true).",
                "dominant_blockers": dominant_blockers,
            }
            if dominant_blockers and not relax_hard_gates:
                error_payload["relax_suggestion"] = True
            err_resp = {
                "is_success": False,
                "candidates": [],
                "best_candidate": None,
                "message": "Все кандидаты отклонены жесткими правилами голосоведения.",
                "error": error_payload,
                "latency_ms": latency,
            }
            if relax_hard_gates:
                err_resp["relaxed"] = True
            return err_resp

        logger.info(
            "Harmonization completed successfully in %.2f ms: evaluated %d plans, found %d solutions (best cost: %.2f)",
            latency,
            len(plans_to_try),
            len(solutions),
            solutions[0]["cost"],
        )

        final_response = {
            "is_success": True,
            "candidates": solutions,
            "best_candidate": solutions[0],
            "message": f"Найдено {len(solutions)} математически оптимальных решений.",
            "latency_ms": latency,
            "error": None,
        }
        if relax_hard_gates:
            final_response["relaxed"] = True
        if self._shadow is None:
            _cache_store(cache_key, final_response)
        return final_response

