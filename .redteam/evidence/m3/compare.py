"""Reproduce M3 fixed-pool and live observations on existing repository fixtures."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
import logging
from pathlib import Path
import runpy
from time import perf_counter
from unittest.mock import patch

from backend import service as backend_service
from backend.service import HarmonizationService, clear_service_cache
from src.harmony.analysis import analyze_melody
from src.harmony.core.types import Key, TimeSignature
from src.harmony.orchestration import _ShadowOrchestrator, _plan_status
from src.harmony.pipeline import Harmonizer
from src.harmony.solver.viterbi import ViterbiSolver, clear_solver_cache
from src.harmony.syntax.grammar import HarmonicGrammar


def notes(pitches):
    return [{"pitch": pitch, "duration": "half"} for pitch in pitches]


def names(plan):
    return [chord.function for chord in plan]


def result_view(result):
    data = asdict(result)
    if not result.is_success:
        data["total_cost"] = None
    return data


def fixed_pool(case, profile, exact, relax=False, tiny=False):
    key = Key.parse(case["key"])
    melody = notes(case["melody"])
    analysis = analyze_melody(melody, TimeSignature.parse("4/4"), False, profile=profile)
    planned = HarmonicGrammar(key).generate_plans([dict(n) for n in analysis.melody], key, 50)
    shadow = _ShadowOrchestrator(snapshot_budget_bytes=1024 if tiny else 2 * 1024 * 1024)
    supplied = list(shadow.plans(analysis, key, max_plans=50))
    assert [list(plan.chords) for plan in supplied] == planned
    options = {
        "allow_extended_ranges": analysis.effective_extended_ranges,
        "allow_adjacent_unisons": False,
        "relax_hard_gates": relax,
    }
    solver = ViterbiSolver()
    clear_solver_cache()
    start = perf_counter()
    legacy = [solver.solve(analysis.melody, plan, key, **options) for plan in planned]
    old_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    reference = [exact(analysis.melody, plan, key, **options) for plan in planned]
    exact_ms = (perf_counter() - start) * 1000
    start = perf_counter()
    shared = list(shadow.solve_plans(planned, analysis.melody, key, **options))
    shared_ms = (perf_counter() - start) * 1000
    assert [plan for plan, _ in shared] == planned
    assert shadow.snapshots.peak_bytes <= (1024 if tiny else 2 * 1024 * 1024)
    assert shadow.plan_statuses == Counter(_plan_status(result) for _, result in shared)
    differences = []
    rows = []
    for i, ((plan, candidate), legacy_result, expected) in enumerate(zip(shared, legacy, reference, strict=True)):
        data = result_view(candidate)
        assert data == result_view(expected), (case["name"], profile, i, data, result_view(expected))
        assert not candidate.is_success or len(candidate.voicings) == len(plan)
        before = result_view(legacy_result)
        differences.extend(
            {"index": i, "chords": names(plan), "field": f, "legacy": old, "exact": data[f]}
            for f, old in before.items() if old != data[f]
        )
        rows.append({
            "chords": names(plan),
            "provenance": supplied[i].provenance,
            "status": _plan_status(candidate),
            "legacy_cost": before["total_cost"],
            "exact_cost": data["total_cost"],
        })

    def ranks(field):
        items = ((i, row[field]) for i, row in enumerate(rows) if row[field] is not None)
        return sorted(items, key=lambda item: round(item[1], 2) if profile == "rest" else item[1])[:3]

    return {
        "case": case["name"], "profile": profile, "relax": relax,
        "planned": rows, "legacy_top": ranks("legacy_cost"), "exact_top": ranks("exact_cost"),
        "differences": differences,
        "states": Counter(row["status"] for row in rows),
        "hits": shadow.snapshots.hits, "computed": shadow.snapshots.computed_layers,
        "peak_snapshot_bytes": shadow.snapshots.peak_bytes,
        "ms": {"legacy": old_ms, "fixed_m2b": exact_ms, "shadow_m3": shared_ms},
    }


def rest(pitches, shadow_enabled, **options):
    clear_service_cache()
    clear_solver_cache()
    service = HarmonizationService()
    shadow = _ShadowOrchestrator() if shadow_enabled else None
    service._shadow = shadow
    solved = []
    calls = []
    fallback = []
    base_solver = shadow if shadow is not None else service.solver
    solve = base_solver.solve
    replan = service._replanning_candidates
    stages = []
    in_fallback = False

    def track_solve(**kwargs):
        result = solve(**kwargs)
        if in_fallback:
            return result
        calls.append({
            "chords": names(kwargs["chords"]), "relaxed": kwargs["relax_hard_gates"],
            "status": _plan_status(result), "cost": result.total_cost if result.is_success else None,
        })
        if result.is_success:
            solved.append((names(kwargs["chords"]), result.total_cost))
        return result

    def track_fallback(**kwargs):
        nonlocal in_fallback
        in_fallback = True
        try:
            response = replan(**kwargs)
            fallback.append(len(response))
            return response
        finally:
            in_fallback = False

    class Observer(logging.Handler):
        def emit(self, record):
            if "reached timeout limit" in record.msg:
                stages.append("deadline")
            if "Early stopping triggered" in record.msg:
                stages.append("stagnation")

    logger = logging.getLogger("backend.service")
    observer = Observer()
    old_level = logger.level
    logger.setLevel(logging.INFO)
    logger.addHandler(observer)
    try:
        with patch.object(base_solver, "solve", track_solve), patch.object(service, "_replanning_candidates", track_fallback):
            response = service.harmonize({"melody": notes(pitches), "key": {"tonic": "C", "mode": "Major"}, **options})
    finally:
        logger.removeHandler(observer)
        logger.setLevel(old_level)
    candidates = response["candidates"]
    assert [candidate["rank"] for candidate in candidates] == list(range(1, len(candidates) + 1))
    assert len(candidates) <= 3
    if solved:
        assert [(c["chords"], c["cost"]) for c in candidates] == [
            (chords, round(cost, 2)) for chords, cost in sorted(solved, key=lambda x: round(x[1], 2))[:3]
        ]
        assert all(c["musicxml"] and c["ascii_score"] for c in candidates)
    if shadow is not None:
        assert stages == shadow.stop_reasons
    return {
        "response": {field: value for field, value in response.items() if field != "latency_ms"},
        "ms": response["latency_ms"], "plans": calls, "fallback": fallback, "stop": stages,
        "rounded_ties": len(solved) - len({round(cost, 2) for _, cost in solved}),
        "hits": shadow.snapshots.hits if shadow else None,
        "peak_snapshot_bytes": shadow.snapshots.peak_bytes if shadow else None,
    }


def facade_cases():
    cases = {
        "top3": ([64, 65, 62, 60], {"max_plans": 50}),
        "strict_first": ([64, 65, 62, 60], {"max_plans": 50, "relax_hard_gates": True}),
        "strict_fallback": ([60, 62, 64, 65, 67], {"relax_hard_gates": True}),
        "fallback": ([72, 71, 69], {"max_plans": 1}),
        "empty_domain": ([72, 84, 72], {}),
        "dd_disabled": ([64, 66, 67, 64, 62, 60], {"allow_secondary_dominants": False}),
        "blocked_rules": ([60, 63, 64, 62, 60], {}),
    }
    findings = {}
    for name, (pitches, options) in cases.items():
        old = rest(pitches, False, **options)
        new = rest(pitches, True, **options)
        assert [r["chords"] for r in old["plans"]] == [r["chords"] for r in new["plans"]], name
        findings[name] = {
            "legacy": old, "shadow": new, "response_equal": old["response"] == new["response"],
        }
    assert all(not row["relaxed"] for row in findings["strict_first"]["shadow"]["plans"])
    assert findings["fallback"]["shadow"]["fallback"] and findings["fallback"]["shadow"]["response"]["is_success"]
    assert findings["empty_domain"]["shadow"]["response"]["error"]["code"] == "NO_FEASIBLE_PLAN"
    assert findings["dd_disabled"]["shadow"]["response"]["error"]["code"] == "SECONDARY_DOMINANTS_DISABLED"
    assert len(findings["top3"]["shadow"]["response"]["candidates"]) == 3
    assert not findings["top3"]["shadow"]["fallback"]
    assert findings["top3"]["shadow"]["rounded_ties"] > 0

    with (
        patch.object(backend_service, "_cache_lookup", side_effect=AssertionError("shared cache read")),
        patch.object(backend_service, "_cache_store", side_effect=AssertionError("shared cache write")),
    ):
        assert rest([64, 65, 62, 60], True)["response"]["is_success"]

    explicit = {}
    chords = ["D", "T"]
    for shadow_enabled in (False, True):
        h = Harmonizer()
        if shadow_enabled:
            h._shadow = _ShadowOrchestrator()
        result = h.harmonize([71, 67], "C Major", chords=chords, relax_hard_gates=True)
        assert result.is_success and len(result.solutions) == 1
        assert names(result.best_solution.chords) == chords
        explicit["shadow" if shadow_enabled else "legacy"] = asdict(result)
    findings["explicit"] = explicit
    return findings


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--m2b-search", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--live-only", action="store_true")
    args = parser.parse_args()
    corpus = runpy.run_path("tests/test_performance.py")["GOLDEN_BENCHMARKS"]
    exact = runpy.run_path(str(args.m2b_search))["solve_fixed_plan_shadow"]
    if args.live_only:
        data = []
        cases = (
            ("c_maj_32", corpus[1]["melody"] * 4, {"max_plans": 50}),
            ("c_maj_64", corpus[1]["melody"] * 8, {"max_plans": 50}),
            ("g_maj_28_dense", corpus[3]["melody"] * 4, {
                "key": {"tonic": "G", "mode": "Major"}, "max_plans": 100,
                "allow_adjacent_unisons": True, "allow_extended_ranges": True,
            }),
        )
        for repetition in range(2):
            for name, pitches, options in cases:
                row = {"repetition": repetition, "case": name, "length": len(pitches)}
                for mode in ((False, True) if repetition == 0 else (True, False)):
                    case = rest(pitches, mode, **options)
                    case["response"] = [
                        {"chords": c["chords"], "cost": c["cost"]} for c in case["response"]["candidates"]
                    ]
                    row["shadow" if mode else "legacy"] = case
                data.append(row)
    else:
        data = {
            "fixed": [fixed_pool(case, profile, exact) for case in corpus for profile in ("python", "rest")],
            "short_relaxed": fixed_pool(corpus[0], "rest", exact, relax=True),
            "tiny_cache": fixed_pool(corpus[1], "python", exact, tiny=True),
            "facades": facade_cases(),
        }
    args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8")


if __name__ == "__main__":
    main()
