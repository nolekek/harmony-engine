"""Bounded request-local analysis, functional planning and note realization."""

from collections import deque
import time

from src.harmony.contracts import HarmonicPlan, RevisionRequest
from src.harmony.form import MelodyAnalyzer
from src.harmony.core.types import Chord, Key, TimeSignature
from src.harmony.syntax.planner import FunctionalHarmonyPlanner


class ThreeModuleWorkflow:
    def __init__(self, owner):
        self.owner = owner
        self.analyzer = MelodyAnalyzer()
        self.planner = FunctionalHarmonyPlanner(owner.grammar if owner._grammar_injected else None)

    @staticmethod
    def _feedback(result, plan, analysis):
        diagnostics = [d for d in result.diagnostics if isinstance(d, dict) and isinstance(d.get("step"), int)]
        step = min((d["step"] for d in diagnostics), default=0)
        step = max(0, min(step, len(analysis.context.melody) - 1))
        counts = {}
        for d in diagnostics:
            if d["step"] != step:
                continue
            for rule, count in d.get("blocking_rules", {}).items():
                counts[rule] = counts.get(rule, 0) + count
        rules = tuple(sorted(counts, key=lambda r: (-counts[r], r))) or ("NO_CANDIDATES",)
        pitch = analysis.context.melody[step]["pitch"]
        out_of_range = not analysis.context.effective_extended_ranges and not 60 <= pitch <= 81
        action = "input_constraint" if out_of_range else "split_phrase" if "SYNTAX_NO_D_TO_S" in rules else "change_functions"
        text = (f"Нота №{step + 1} вне выбранного диапазона; функции этого не исправят." if out_of_range else
                f"Конфликт около ноты №{step + 1}: {', '.join(rules)}. Проверить функции и поддержанную мелодией границу фразы.")
        return RevisionRequest(step, rules, action, text, tuple(c.function for c in plan.chords))

    def run(self, melody, key, chords=None, time_signature="4/4", max_plans=60,
            allow_extended_ranges=False, allow_replanning=True, allow_adjacent_unisons=False,
            relax_hard_gates=False, allow_secondary_dominants=True, deadline=None, profile="python"):
        from src.harmony.pipeline import HarmonizationResult, HarmonizationSolution
        from src.harmony.export.ascii import format_ascii_score

        key = Key.parse(key)
        chords = [c if isinstance(c, Chord) else Chord(function=str(c)) for c in chords] if chords else None
        trace = []
        if relax_hard_gates:
            budget = max(0.0, deadline - time.perf_counter()) if deadline is not None else None
            strict = self.run(melody, key, chords, time_signature, max_plans, allow_extended_ranges,
                              allow_replanning, allow_adjacent_unisons, False, allow_secondary_dominants, deadline, profile)
            if strict.is_success:
                return strict
            trace = strict.module_trace + [{"from": "coordinator", "to": "notes", "reason": "explicit_relaxed_retry"}]
            if budget is not None:
                deadline = time.perf_counter() + budget

        def expired():
            return deadline is not None and time.perf_counter() >= deadline

        if expired():
            return HarmonizationResult(False, [], None, "Search budget exhausted.", search_status="budget_exhausted")
        analysis = self.analyzer.analyze(melody, TimeSignature.parse(time_signature), allow_extended_ranges,
                                         profile=profile, key=key)
        trace.append({"from": "analysis", "to": "functions", "reason": "analysis_ready", "revision": 0})

        def plans_for_analysis():
            return list(self.planner.iter_plans(analysis.context, key, max_plans=max_plans,
                                               chords=chords, allow_secondary_dominants=allow_secondary_dominants))

        queue = deque(plans_for_analysis())
        only_secondary = getattr(self.planner, "only_secondary_plans", False)
        seen = set()
        requests_seen = set()
        hypotheses_seen = {tuple(analysis.summary()["boundaries"])}
        failed = []
        solutions = []
        pending_analysis = None
        evaluated = 0
        # The same solver-call ceiling applies to the feedback and ablation routes.
        evaluation_limit = max(len(queue), max_plans * 3)
        direct_limit = max(len(queue), max_plans * 2)
        patches_added = 0
        patch_limit = max_plans // 2
        while (queue or pending_analysis) and evaluated < direct_limit and not expired():
            if not queue:
                if solutions or analysis.revision >= 2 or pending_analysis is None:
                    break
                updated = self.analyzer.revise(analysis, pending_analysis)
                pending_analysis = None
                if updated is None or tuple(updated.summary()["boundaries"]) in hypotheses_seen:
                    break
                trace.append({"from": "functions", "to": "analysis", "reason": "diagnostic_form_revision",
                              "request": updated.changes[-1]})
                analysis = updated
                hypotheses_seen.add(tuple(analysis.summary()["boundaries"]))
                failed = []
                queue = deque(plans_for_analysis())
                trace.append({"from": "analysis", "to": "functions", "reason": "analysis_ready", "revision": analysis.revision})
                if not queue:
                    break
            plan = queue.popleft()
            ctx = analysis.context
            signature = (tuple(analysis.summary()["boundaries"]), tuple(c.function for c in plan.chords))
            if signature in seen:
                continue
            seen.add(signature)
            trace.append({"from": "functions", "to": "notes", "reason": "plan_ready", "revision": analysis.revision,
                          "provenance": plan.provenance})
            result = self.owner.solver.solve(melody=ctx.melody, chords=list(plan.chords), key=key,
                                            allow_extended_ranges=ctx.effective_extended_ranges,
                                            allow_adjacent_unisons=allow_adjacent_unisons, relax_hard_gates=relax_hard_gates)
            evaluated += 1
            if result.is_success and result.voicings:
                trace.append({"from": "notes", "to": "functions", "reason": "plan_realized",
                              "cost": result.total_cost, "provenance": plan.provenance,
                              "chords": [c.function for c in plan.chords], "revision": analysis.revision})
                solutions.append(HarmonizationSolution(
                    chords=list(plan.chords), voicings=result.voicings, cost=result.total_cost,
                    ascii_score=format_ascii_score(result.voicings, list(plan.chords), key=f"{key.tonic} {key.mode}"),
                    durations=ctx.durations, time_signature=str(TimeSignature.parse(time_signature)), metric_info=ctx.metric_info,
                    had_relaxed_violations=result.had_relaxed_violations, relaxed_rule_ids=list(result.relaxed_rule_ids)))
                continue
            if not result.diagnostics and result.message.startswith("Early stopping:"):
                trace.append({"from": "notes", "to": "functions", "reason": "plan_search_converged"})
                continue
            failed.append((list(plan.chords), result))
            request = self._feedback(result, plan, analysis)
            trace.append({"from": "notes", "to": "functions", "reason": "plan_not_realizable",
                          "revision": analysis.revision, "request": request.as_dict()})
            if not allow_replanning or chords or request.action == "input_constraint" or expired():
                continue
            request_key = (signature, request.step, request.rule_ids)
            if plan.provenance != "diagnostic_revision" and request_key not in requests_seen and patches_added < patch_limit:
                requests_seen.add(request_key)
                alternatives = list(self.planner.revise(analysis, key, request,
                                    allow_secondary_dominants=allow_secondary_dominants, limit=min(4, patch_limit - patches_added)))
                if alternatives:
                    trace.append({"from": "functions", "to": "notes", "reason": "targeted_function_repair",
                                  "request": request.as_dict(), "alternatives": len(alternatives)})
                    patches_added += len(alternatives)
                    queue.extend(alternatives)
            if request.action == "split_phrase":
                pending_analysis = request
            else:
                # Only a nearby uncertain phrase boundary may be reconsidered.
                nearby = [p.start for p in analysis.phrases if p.start and abs(p.start - request.step) <= 1
                          and p.start not in analysis.locked]
                if nearby:
                    target = min(nearby, key=lambda i: abs(i - request.step))
                    pending_analysis = RevisionRequest(target, request.rule_ids, "merge_phrase",
                        f"Конфликт около ноты №{request.step + 1}: проверить соседнюю предполагаемую границу №{target + 1}.",
                        request.failed_chords, "functions")

        # Retain bounded tail repair when direct local alternatives were insufficient.
        if (not solutions and allow_replanning and allow_secondary_dominants and not chords
                and not expired() and evaluated < evaluation_limit):
            ctx = analysis.context
            trace.append({"from": "notes", "to": "functions", "reason": "local_function_repair",
                          "request": self._feedback(failed[0][1], HarmonicPlan(tuple(failed[0][0]), "diagnostic_revision"), analysis).as_dict() if failed else None})
            tail_stats = {}
            repaired = self.owner._replan(melody=ctx.melody, key=key, failed_plans=failed,
                allow_extended_ranges=ctx.effective_extended_ranges, durations_list=ctx.durations,
                time_signature=str(TimeSignature.parse(time_signature)), metric_info=ctx.metric_info,
                timeout_sec=min(2.0, max(0.0, deadline - time.perf_counter())) if deadline is not None else 2.0,
                allow_adjacent_unisons=allow_adjacent_unisons, relax_hard_gates=relax_hard_gates,
                auto_extended_ranges=ctx.auto_extended_ranges, max_attempts=evaluation_limit - evaluated,
                attempt_stats=tail_stats)
            evaluated += tail_stats.get("solver_calls", 0)
            if repaired:
                solutions = repaired.solutions
        solutions.sort(key=lambda s: s.cost)
        # Keep distinct function/voice solutions rather than duplicate repaired plans.
        unique = []
        fingerprints = set()
        for sol in solutions:
            fingerprint = (tuple(c.function for c in sol.chords), tuple((v.s, v.a, v.t, v.b) for v in sol.voicings))
            if fingerprint not in fingerprints:
                fingerprints.add(fingerprint)
                unique.append(sol)
        solutions = unique[:3]
        status = "solved" if solutions else "budget_exhausted" if expired() else "secondary_dominants_disabled" if only_secondary else "revision_limit"
        trace.append({"from": "notes", "to": "coordinator", "reason": status, "evaluated_plans": evaluated})
        return HarmonizationResult(bool(solutions), solutions, solutions[0] if solutions else None,
            message=f"Found {len(solutions)} solutions." if solutions else "Search budget exhausted." if expired() else "No solution found among the evaluated plans within the search limits.",
            had_relaxed_violations=any(s.had_relaxed_violations for s in solutions),
            relaxed_rule_ids=sorted({r for s in solutions for r in s.relaxed_rule_ids}),
            auto_extended_ranges=analysis.context.auto_extended_ranges,
            diagnostics=[] if solutions else [d for _, r in failed[:5] for d in r.diagnostics][:5],
            analysis=analysis.summary(), module_trace=trace, search_status=status)
