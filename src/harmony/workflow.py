"""Bounded request-local analysis, functional planning and note realization."""

from collections import deque
from copy import copy
import time

from src.harmony.contracts import HarmonicPlan, RevisionRequest
from src.harmony.form import MelodyAnalyzer
from src.harmony.core.types import Chord, Key, TimeSignature
from src.harmony.rules.engine import RuleEngine
from src.harmony.solver.reachable import find_reachable_plan
from src.harmony.solver.viterbi import SolverResult, ViterbiSolver
from src.harmony.syntax.planner import FunctionalHarmonyPlanner


def _proven_failed_prefix(result: SolverResult, plan: HarmonicPlan) -> tuple[Chord, ...] | None:
    """Summarize an exact strict fixed-plan failure, including its lookahead."""
    if result.is_success or not result.step_diagnostics:
        return None
    steps = (diag.get("step") for diag in result.diagnostics if isinstance(diag, dict))
    stop = min((i for i in steps if isinstance(i, int) and 0 <= i < len(result.step_diagnostics)), default=None)
    # Anticipation and cadential gates read the following function.
    return None if stop is None else plan.chords[:stop + 2]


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

        def plans_for_analysis(plan_limit=None):
            return list(self.planner.iter_plans(analysis.context, key, max_plans=plan_limit or max_plans,
                                               chords=chords, allow_secondary_dominants=allow_secondary_dominants))

        queue = deque(plans_for_analysis())
        initial_analysis = analysis
        seed_plans = tuple(queue)
        solver = self.owner.solver
        engine = getattr(solver, "rule_engine", None)
        native_strict = (
            allow_replanning and not relax_hard_gates and not chords
            and not self.owner._grammar_injected and type(solver) is ViterbiSolver
            and not {"solve", "_solve_fixed_plan"} & vars(solver).keys()
            and type(engine) is RuleEngine and engine.style_scorer is None
            and not {"validate", "compute_initial_cost", "compute_soft_cost",
                     "compute_functional_cost"} & vars(engine).keys()
        )
        # Legacy failure recovery remains restricted to its original route.
        strict_default = native_strict and allow_secondary_dominants and 16 <= len(analysis.context.melody) <= 128
        exhausted_prefixes = {}
        skipped_prefixes = 0
        recovered = False
        analyses_tested = [analysis]
        only_secondary = getattr(self.planner, "only_secondary_plans", False)
        seen = set()
        requests_seen = set()
        hypotheses_seen = {tuple(analysis.summary()["boundaries"])}
        failed = []
        solutions = []
        solution_contexts = {}
        pending_analyses = {}
        initial_tail_attempted = False
        evaluated = 0
        # The same solver-call ceiling applies to the feedback and ablation routes.
        evaluation_limit = max(len(queue), max_plans * 3)
        direct_limit = max(len(queue), max_plans * 2)
        patches_added = 0
        patch_limit = max_plans // 2
        def retain(items, context):
            for item in items:
                solutions.append(item)
                solution_contexts[id(item)] = context

        def tail_repair():
            nonlocal evaluated
            ctx = analysis.context
            trace.append({"from": "notes", "to": "functions", "reason": "local_function_repair",
                          "revision": analysis.revision,
                          "request": self._feedback(failed[0][1], HarmonicPlan(tuple(failed[0][0]), "diagnostic_revision"), analysis).as_dict() if failed else None})
            stats = {}
            repaired = self.owner._replan(melody=ctx.melody, key=key, failed_plans=failed,
                allow_extended_ranges=ctx.effective_extended_ranges, durations_list=ctx.durations,
                time_signature=str(TimeSignature.parse(time_signature)), metric_info=ctx.metric_info,
                timeout_sec=min(2.0, max(0.0, deadline - time.perf_counter())) if deadline is not None else 2.0,
                allow_adjacent_unisons=allow_adjacent_unisons, relax_hard_gates=relax_hard_gates,
                auto_extended_ranges=ctx.auto_extended_ranges, max_attempts=evaluation_limit - evaluated,
                attempt_stats=stats)
            evaluated += stats.get("solver_calls", 0)
            if repaired:
                retain(repaired.solutions, analysis)

        def recover_reachable():
            nonlocal evaluated, recovered
            if (recovered or not strict_default or not skipped_prefixes
                    or analysis is not initial_analysis or solutions or expired() or evaluated >= evaluation_limit):
                return
            recovered = True
            ctx = analysis.context
            grammar, options = self.planner.recovery_options(ctx, key, seed_plans)
            stop = time.perf_counter() + 1.5
            if deadline is not None:
                stop = min(stop, deadline)
            # The REST service's engine can be shared among concurrent requests.
            # Keep range and unison settings isolated during this recovery search.
            recovery_engine = copy(engine)
            plan = find_reachable_plan(
                ctx, key, grammar, options, engine=recovery_engine,
                allow_adjacent_unisons=allow_adjacent_unisons,
                deadline=stop, max_states=max_plans * 32,
            )
            trace.append({"from": "notes", "to": "functions", "reason": "reachable_prefix_search",
                          "found_plan": plan is not None})
            if plan is None or expired():
                return
            result = ViterbiSolver(rule_engine=recovery_engine).solve(
                melody=ctx.melody, chords=plan.chords, key=key,
                allow_extended_ranges=ctx.effective_extended_ranges,
                allow_adjacent_unisons=allow_adjacent_unisons,
            )
            evaluated += 1
            if result.is_success and result.voicings:
                retain([HarmonizationSolution(
                    chords=list(plan.chords), voicings=result.voicings, cost=result.total_cost,
                    ascii_score=format_ascii_score(result.voicings, list(plan.chords), key=f"{key.tonic} {key.mode}"),
                    durations=ctx.durations, time_signature=str(TimeSignature.parse(time_signature)),
                    metric_info=ctx.metric_info,
                )], analysis)

        def can_tail():
            return (allow_replanning and allow_secondary_dominants and not chords
                    and not expired() and evaluated < evaluation_limit)

        while (queue or pending_analyses) and evaluated < direct_limit and not expired():
            if not queue:
                recover_reachable()
                # Complete the original function-repair route before comparing
                # form, so a replacement cannot discard its valid incumbent.
                if (analysis is initial_analysis and not initial_tail_attempted and not solutions
                        and can_tail() and not any(key[1] == "split_phrase" for key in pending_analyses)):
                    initial_tail_attempted = True
                    tail_repair()
                if len(hypotheses_seen) >= 3 or not pending_analyses or evaluated >= direct_limit or expired():
                    break
                updated = None
                for target, (support, request) in sorted(pending_analyses.items(),
                        key=lambda item: (-item[1][0], item[0])):
                    pending_analyses.pop(target)
                    candidate = self.analyzer.revise(initial_analysis, request)
                    if candidate is not None and tuple(candidate.summary()["boundaries"]) not in hypotheses_seen:
                        updated = candidate
                        break
                if updated is None:
                    break
                trace.append({"from": "functions", "to": "analysis", "reason": "diagnostic_form_revision",
                              "request": updated.changes[-1], "incumbent_cost": min((s.cost for s in solutions), default=None)})
                analysis = updated
                analyses_tested.append(analysis)
                hypotheses_seen.add(tuple(analysis.summary()["boundaries"]))
                failed = []
                # Bound both planning and realization for long alternatives;
                # the original analysis always receives the full search pool.
                # Longer realizations cost more; reduce the alternative slice
                # by length without spending the original incumbent's budget.
                form_slice = max(1, max_plans // max(3, len(analysis.context.melody) // 4))
                form_beam = max(1, max_plans * min(16, len(analysis.context.melody)) // len(analysis.context.melody))
                queue = deque(plans_for_analysis(form_beam)[:form_slice])
                trace.append({"from": "analysis", "to": "functions", "reason": "analysis_ready",
                              "revision": analysis.revision, "boundaries": analysis.summary()["boundaries"]})
                if not queue:
                    continue
            plan = queue.popleft()
            ctx = analysis.context
            signature = (tuple(analysis.summary()["boundaries"]), tuple(c.function for c in plan.chords))
            if signature in seen:
                continue
            seen.add(signature)
            prefix_cache = exhausted_prefixes.setdefault(id(analysis), set()) if strict_default else set()
            if any(plan.chords[:len(prefix)] == prefix for prefix in prefix_cache):
                skipped_prefixes += 1
                continue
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
                solution_contexts[id(solutions[-1])] = analysis
                continue
            if not result.diagnostics and result.message.startswith("Early stopping:"):
                trace.append({"from": "notes", "to": "functions", "reason": "plan_search_converged"})
                continue
            failed.append((list(plan.chords), result))
            if strict_default:
                impossible = _proven_failed_prefix(result, plan)
                if impossible is not None:
                    prefix_cache.add(impossible)
            request = self._feedback(result, plan, analysis)
            trace.append({"from": "notes", "to": "functions", "reason": "plan_not_realizable",
                          "revision": analysis.revision, "request": request.as_dict()})
            if not allow_replanning or chords or request.action == "input_constraint" or expired():
                continue
            request_key = (signature, request.step, request.rule_ids)
            if (analysis is initial_analysis and plan.provenance != "diagnostic_revision"
                    and request_key not in requests_seen and patches_added < patch_limit):
                requests_seen.add(request_key)
                alternatives = list(self.planner.revise(analysis, key, request,
                                    allow_secondary_dominants=allow_secondary_dominants, limit=min(4, patch_limit - patches_added)))
                if alternatives:
                    trace.append({"from": "functions", "to": "notes", "reason": "targeted_function_repair",
                                  "request": request.as_dict(), "alternatives": len(alternatives)})
                    patches_added += len(alternatives)
                    queue.extend(alternatives)
            if analysis is not initial_analysis:
                continue
            form_request = None
            if request.action == "split_phrase":
                form_request = request
            else:
                nearby = [p.start for p in analysis.phrases if p.start and abs(p.start - request.step) <= 1
                          and p.start not in analysis.locked]
                if nearby:
                    target = min(nearby, key=lambda i: (abs(i - request.step), i))
                    form_request = RevisionRequest(target, request.rule_ids, "merge_phrase",
                        f"Конфликт около ноты №{request.step + 1}: проверить соседнюю предполагаемую границу №{target + 1}.",
                        request.failed_chords, "functions")
            if form_request:
                target = (form_request.step, form_request.action)
                support, first_request = pending_analyses.get(target, (0, form_request))
                pending_analyses[target] = (support + 1, first_request)

        recover_reachable()
        if not solutions and can_tail() and not (analysis is initial_analysis and initial_tail_attempted):
            tail_repair()
        cadential_choice = None
        # Do not interpret synthesized durations for pitch-only input as
        # evidence of where a cadence is metrically articulated.
        scored_close = all(isinstance(note, dict) and note.get("duration") is not None for note in melody[-3:])
        if (native_strict and scored_close and 4 <= len(initial_analysis.context.melody) <= 128
                and max_plans >= 3 and not expired()):
            context = solution_contexts[id(min(solutions, key=lambda s: s.cost))] if solutions else initial_analysis
            ctx = context.context
            if (proposal := self.planner.cadential_options(
                    ctx, key, seed_plans, allow_secondary_dominants=allow_secondary_dominants)):
                grammar, alternatives = proposal
                stop = time.perf_counter() + 0.65
                if deadline is not None:
                    stop = min(stop, deadline)
                cadential_engine = copy(engine)
                for options, suffix_size in alternatives:
                    if time.perf_counter() >= stop or evaluated >= evaluation_limit:
                        break
                    if existing := [s for s in solutions if solution_contexts[id(s)] is context
                                    and all(chord in row for chord, row in zip(s.chords[-suffix_size:], options[-suffix_size:]))]:
                        # A strictly realized cadential solution already exists.
                        cadential_choice = min(existing, key=lambda s: s.cost)
                        break
                    # Leave part of the optional budget for fixed-plan verification.
                    now = time.perf_counter()
                    verify_reserve = min(0.20, (stop - now) / 3)
                    plan = find_reachable_plan(ctx, key, grammar, options, engine=cadential_engine,
                        allow_adjacent_unisons=allow_adjacent_unisons, deadline=stop - verify_reserve,
                        max_states=max_plans * 32)
                    if plan is None or time.perf_counter() >= stop - verify_reserve:
                        continue
                    result = ViterbiSolver(rule_engine=cadential_engine).solve(
                        melody=ctx.melody, chords=plan.chords, key=key,
                        allow_extended_ranges=ctx.effective_extended_ranges,
                        allow_adjacent_unisons=allow_adjacent_unisons)
                    evaluated += 1
                    if result.is_success and result.voicings and not expired():
                        cadential_choice = HarmonizationSolution(
                            chords=list(plan.chords), voicings=result.voicings, cost=result.total_cost,
                            ascii_score=format_ascii_score(result.voicings, list(plan.chords), key=f"{key.tonic} {key.mode}"),
                            durations=ctx.durations, time_signature=str(TimeSignature.parse(time_signature)),
                            metric_info=ctx.metric_info)
                        retain([cadential_choice], context)
                        break
                trace.append({"from": "functions", "to": "notes", "reason": "closing_cadence",
                              "found_plan": cadential_choice is not None})
        if solutions:
            # All returned candidates share the winning form. Never describe
            # a retained solution using the last, possibly worse hypothesis.
            winner = cadential_choice or min(solutions, key=lambda s: s.cost)
            analysis = solution_contexts[id(winner)]
            chosen = tuple(analysis.summary()["boundaries"])
            initial_cost = min((s.cost for s in solutions if solution_contexts[id(s)] is initial_analysis), default=None)
            for context in analyses_tested:
                if context is initial_analysis:
                    continue
                cost = min((s.cost for s in solutions if solution_contexts[id(s)] is context), default=None)
                trace.append({"from": "analysis", "to": "coordinator",
                              "reason": "form_revision_selected" if context is analysis else "form_revision_rejected",
                              "boundaries": context.summary()["boundaries"], "cost": cost,
                              "initial_cost": initial_cost, "request": context.changes[-1]})
            solutions = [s for s in solutions if tuple(solution_contexts[id(s)].summary()["boundaries"]) == chosen]

        flow_choice = None
        if native_strict and scored_close and 12 <= len(analysis.context.melody) <= 128 and solutions and not expired():
            ctx = analysis.context
            base = cadential_choice or min(solutions, key=lambda s: s.cost)
            engine_flow = copy(engine)
            stop = min(deadline, time.perf_counter() + 0.5) if deadline is not None else time.perf_counter() + 0.5

            def realize_flow(changed):
                nonlocal evaluated
                if evaluated >= evaluation_limit or time.perf_counter() + 0.055 >= stop:
                    return None
                r = ViterbiSolver(rule_engine=engine_flow).solve(
                    ctx.melody, changed, key, allow_extended_ranges=ctx.effective_extended_ranges,
                    allow_adjacent_unisons=allow_adjacent_unisons)
                evaluated += 1
                if not r.is_success or not r.voicings or time.perf_counter() >= stop:
                    return None
                ch = list(changed)
                return HarmonizationSolution(
                    chords=ch, voicings=r.voicings, cost=r.total_cost,
                    ascii_score=format_ascii_score(r.voicings, ch, key=f"{key.tonic} {key.mode}"),
                    durations=ctx.durations, time_signature=base.time_signature, metric_info=ctx.metric_info)

            def motion(solution):
                return sum(abs(y - x) + max(0, abs(y - x) - 4)
                           for a, b in zip(solution.voicings, solution.voicings[1:])
                           for x, y in ((a.a, b.a), (a.t, b.t), (a.b, b.b)))

            def soft_penalty(solution):
                voices, chords = solution.voicings, solution.chords
                return sum(
                    v.penalty for i, current in enumerate(voices)
                    for v in engine_flow.validate(
                        voices[i - 1] if i else None, current, chords[i - 1] if i else None, chords[i],
                        key=key, is_downbeat=ctx.melody[i]["is_downbeat"], is_final_chord=i == len(voices) - 1,
                        phrase_boundary=bool(ctx.melody[i].get("phrase_boundary")),
                        prev2_voicing=voices[i - 2] if i >= 2 else None,
                        prev2_chord=chords[i - 2] if i >= 2 else None,
                        next_voicing=voices[i + 1] if i + 1 < len(voices) else None,
                        next_chord=chords[i + 1] if i + 1 < len(voices) else None,
                        metric_strength=ctx.melody[i].get("metric_strength"),
                        next_metric_strength=ctx.melody[i + 1].get("metric_strength") if i + 1 < len(voices) else None,
                    ).violations if not v.is_hard
                )

            ornaments = self.planner.ornamental_plan(ctx, key, base.chords)
            if ornaments != tuple(base.chords) and (variant := realize_flow(ornaments)):
                # Holding the harmony should not make the lower voices jerkier.
                if motion(variant) <= motion(base) and soft_penalty(variant) <= soft_penalty(base):
                    flow_choice = variant

            if flow_choice is not None:
                # A noncadential repeated root-position dominant can be
                # inverted as a unit if it makes the bass/inner lines smoother.
                start = 1
                end = ctx.cadence_windows[-1][0] if ctx.cadence_windows else len(base.chords)
                for _ in range(4):
                    while start + 1 < end and not (
                            flow_choice.chords[start].function == flow_choice.chords[start + 1].function == "D"
                            and ctx.melody[start]["pitch"] == ctx.melody[start + 1]["pitch"]
                            and not ctx.melody[start + 1].get("phrase_boundary")):
                        start += 1
                    if start + 1 >= end:
                        break
                    tail = start + 2
                    while (tail < end and flow_choice.chords[tail].function == "D"
                           and ctx.melody[tail]["pitch"] == ctx.melody[start]["pitch"]
                           and not ctx.melody[tail].get("phrase_boundary")):
                        tail += 1
                    if tail < end and not ctx.melody[tail].get("phrase_boundary"):
                        changed = flow_choice.chords[:]
                        changed[start:tail] = [Chord("D6")] * (tail - start)
                        if ((variant := realize_flow(changed)) and motion(variant) < motion(flow_choice)
                                and soft_penalty(variant) <= soft_penalty(flow_choice)):
                            flow_choice = variant
                    start = tail
                color = self.planner.sustained_color_plans(ctx, key, flow_choice.chords)
                for _ in range(2):
                    span = next(color, None)
                    if span is None:
                        break
                    start, end, function = span
                    changed = flow_choice.chords[:]
                    changed[start:end] = [function] * (end - start)
                    if ((variant := realize_flow(changed)) and motion(variant) < motion(flow_choice)
                            and soft_penalty(variant) <= soft_penalty(flow_choice)):
                        flow_choice = variant
            # Compare a short chromatic passage against its applied reading,
            # without dropping the actual local goals or the original candidate.
            incumbent = flow_choice or base
            removed = []
            for index, alternatives in self.planner.brief_applied_passages(ctx, key, incumbent.chords):
                if len(removed) >= 3 or time.perf_counter() + 0.055 >= stop:
                    break
                best = None
                old_motion, old_soft = motion(incumbent), soft_penalty(incumbent)
                for chord in alternatives:
                    changed = incumbent.chords[:]
                    changed[index] = chord
                    if (variant := realize_flow(changed)) and motion(variant) <= old_motion and soft_penalty(variant) <= old_soft:
                        if best is None or (motion(variant), variant.cost) < (motion(best), best.cost):
                            best = variant
                if best is not None:
                    removed.append({"event": index + 1, "from": incumbent.chords[index].function,
                                    "to": best.chords[index].function})
                    incumbent = flow_choice = best
            if removed:
                trace.append({"from": "functions", "to": "notes", "reason": "brief_chromatic_passing",
                              "changes": removed})
            if flow_choice is not None:
                retain([flow_choice], analysis)
                trace.append({"from": "functions", "to": "notes", "reason": "harmonic_rhythm_preferred",
                              "old_motion": motion(base), "new_motion": motion(flow_choice)})
        solutions.sort(key=lambda s: (s is not flow_choice, s is not cadential_choice, s.cost))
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
        if skipped_prefixes:
            trace.append({"from": "notes", "to": "functions", "reason": "known_unreachable_prefix",
                          "skipped_plans": skipped_prefixes})
        trace.append({"from": "notes", "to": "coordinator", "reason": status, "evaluated_plans": evaluated})
        return HarmonizationResult(bool(solutions), solutions, solutions[0] if solutions else None,
            message=f"Found {len(solutions)} solutions." if solutions else "Search budget exhausted." if expired() else "No solution found among the evaluated plans within the search limits.",
            had_relaxed_violations=any(s.had_relaxed_violations for s in solutions),
            relaxed_rule_ids=sorted({r for s in solutions for r in s.relaxed_rule_ids}),
            auto_extended_ranges=analysis.context.auto_extended_ranges,
            diagnostics=[] if solutions else [d for _, r in failed[:5] for d in r.diagnostics][:5],
            analysis=analysis.summary(), module_trace=trace, search_status=status)
