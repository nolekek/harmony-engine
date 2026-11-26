"""Three cooperating modules with bounded, request-local feedback."""

import time
from typing import Any

from src.harmony.form import MelodyAnalyzer
from src.harmony.core.types import Chord, Key, TimeSignature
from src.harmony.syntax.planner import FunctionalHarmonyPlanner


class ThreeModuleWorkflow:
    def __init__(self, owner):
        self.owner = owner
        self.analyzer = MelodyAnalyzer()
        self.planner = FunctionalHarmonyPlanner(owner.grammar if owner._grammar_injected else None)

    def run(self, melody, key, chords=None, time_signature="4/4", max_plans=60,
            allow_extended_ranges=False, allow_replanning=True,
            allow_adjacent_unisons=False, relax_hard_gates=False,
            allow_secondary_dominants=True, deadline=None, profile="python"):
        from src.harmony.pipeline import HarmonizationResult, HarmonizationSolution
        from src.harmony.export.ascii import format_ascii_score

        chords = [c if isinstance(c, Chord) else Chord(function=str(c)) for c in chords] if chords else None
        key = Key.parse(key)
        ts = TimeSignature.parse(time_signature)
        trace: list[dict[str, Any]] = []
        failed = []
        solutions = []
        seen = set()
        expired = False
        only_secondary = False
        analysis = None
        # No implicit hard relaxation: exhaust the strict workflow first.
        if relax_hard_gates:
            retry_budget = max(0.0, deadline - time.perf_counter()) if deadline is not None else None
            strict = self.run(melody, key, chords, time_signature, max_plans,
                              allow_extended_ranges, allow_replanning,
                              allow_adjacent_unisons, False, allow_secondary_dominants, deadline, profile)
            if strict.is_success:
                return strict
            if retry_budget is not None:
                deadline = time.perf_counter() + retry_budget
            trace.extend(strict.module_trace)
            trace.append({"from": "coordinator", "to": "notes", "reason": "explicit_relaxed_retry"})

        for revision in range(3 if allow_replanning and not chords else 1):
            if deadline is not None and time.perf_counter() >= deadline:
                expired = True
                break
            analysis = self.analyzer.analyze(melody, ts, allow_extended_ranges, revision=revision, profile=profile)
            ctx = analysis.context
            trace.append({"from": "analysis", "to": "functions", "reason": "analysis_ready", "revision": revision})
            plans = list(self.planner.iter_plans(
                ctx, key, max_plans=max_plans, chords=chords,
                allow_secondary_dominants=allow_secondary_dominants))
            only_secondary = getattr(self.planner, "only_secondary_plans", False)
            if deadline is not None and time.perf_counter() >= deadline:
                expired = True
                break
            for plan in plans:
                if deadline is not None and time.perf_counter() >= deadline:
                    expired = True
                    break
                signature = (tuple(n.get("phrase_boundary") for n in ctx.melody), tuple(c.function for c in plan.chords))
                if signature in seen:
                    continue
                seen.add(signature)
                trace.append({"from": "functions", "to": "notes", "reason": "plan_ready", "revision": revision})
                result = self.owner.solver.solve(
                    melody=ctx.melody, chords=list(plan.chords), key=key,
                    allow_extended_ranges=ctx.effective_extended_ranges,
                    allow_adjacent_unisons=allow_adjacent_unisons,
                    relax_hard_gates=relax_hard_gates)
                if deadline is not None and time.perf_counter() >= deadline:
                    expired = True
                if result.is_success and result.voicings:
                    solutions.append(HarmonizationSolution(
                        chords=list(plan.chords), voicings=result.voicings, cost=result.total_cost,
                        ascii_score=format_ascii_score(result.voicings, list(plan.chords), key=f"{key.tonic} {key.mode}"),
                        durations=ctx.durations, time_signature=str(ts), metric_info=ctx.metric_info,
                        had_relaxed_violations=result.had_relaxed_violations,
                        relaxed_rule_ids=list(result.relaxed_rule_ids)))
                else:
                    failed.append((list(plan.chords), result))
                    trace.append({"from": "notes", "to": "functions", "reason": "plan_not_realizable",
                                  "revision": revision, "diagnostics": result.diagnostics[:3]})
            if not solutions and allow_replanning and allow_secondary_dominants and not chords and not expired:
                trace.append({"from": "notes", "to": "functions", "reason": "local_function_repair"})
                remaining = max(0.0, deadline - time.perf_counter()) if deadline is not None else 2.0
                repaired = self.owner._replan(
                    melody=ctx.melody, key=key, failed_plans=failed,
                    allow_extended_ranges=ctx.effective_extended_ranges,
                    durations_list=ctx.durations, time_signature=str(ts), metric_info=ctx.metric_info,
                    timeout_sec=min(2.0, remaining), allow_adjacent_unisons=allow_adjacent_unisons,
                    relax_hard_gates=relax_hard_gates, auto_extended_ranges=ctx.auto_extended_ranges)
                if deadline is not None and time.perf_counter() >= deadline:
                    expired = True
                if repaired:
                    solutions = repaired.solutions
                    if not allow_secondary_dominants:
                        solutions = [s for s in solutions if not any(c.function.startswith("DD") for c in s.chords)]
            if solutions or expired:
                break
            if revision < 2 and allow_replanning and not chords:
                trace.append({"from": "functions", "to": "analysis",
                              "reason": "no_plan" if not plans else "plans_not_realizable",
                              "revision": revision + 1})

        if analysis is None:
            return HarmonizationResult(False, [], None, "Search budget exhausted.", module_trace=trace,
                                       search_status="budget_exhausted")
        ctx = analysis.context
        solutions.sort(key=lambda s: s.cost)
        solutions = solutions[:3]
        trace.append({"from": "notes", "to": "coordinator", "reason": "solved" if solutions else "budget_exhausted" if expired else "revision_limit"})
        return HarmonizationResult(
            is_success=bool(solutions), solutions=solutions, best_solution=solutions[0] if solutions else None,
            message=f"Found {len(solutions)} solutions." if solutions else "Search budget exhausted; no impossibility claim." if expired else "All candidate plans were rejected by hard voice-leading constraints within the revision/search budget." if failed else "No functional plan found within the revision budget.",
            had_relaxed_violations=any(s.had_relaxed_violations for s in solutions),
            relaxed_rule_ids=sorted({rid for s in solutions for rid in s.relaxed_rule_ids}),
            auto_extended_ranges=ctx.auto_extended_ranges,
            diagnostics=[] if solutions else [d for _, r in failed[:5] for d in r.diagnostics][:5],
            analysis=analysis.summary(), module_trace=trace,
            search_status="solved" if solutions else "budget_exhausted" if expired else "secondary_dominants_disabled" if only_secondary else "revision_limit")
