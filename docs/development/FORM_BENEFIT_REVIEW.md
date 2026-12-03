# Independent review — useful form comparison and Ode regression

Date: 2026-11-27. Base: fe0d71b. Scope: `FORM_BENEFIT_TASK.md`, the current internal workflow/grammar/session-key diff and native regression tests. Classification YELLOW within the already approved three-module architecture. Reviewer owns this document only; source and test files were not edited. No CPU benchmark or full suite was run concurrently with the Orchestrator.

## Final independent source finding

**Recommendation: ready for integration into D:/Harmony.** No remaining blocker identified in the inspected implementation, including the final length-dependent realization and planning bounds. Final full-suite, focused, frozen-source counterfactual, Ruff and frontend evidence has now been inspected. The Orchestrator must complete the planned installed-copy REST/browser validation after integration; this review does not claim that those subsequent checks have already run.

## Design and correctness checks

- Candidate solutions retain their producing analysis. A worse comparison cannot overwrite an already found incumbent. Stable cost ties retain the earlier solution/context. All returned candidates are filtered to the winning boundary hypothesis, and the top-level analysis is taken from that winner, rather than the last explored hypothesis.
- Form requests are ranked from actual failed-event evidence; up to two supported alternatives are revised independently from the original analysis. Explicit decisions remain protected by `MelodyAnalyzer.revise`. Repeated equivalent hypotheses are not revisited.
- The established original local-tail route is attempted before non-syntax form comparisons when it is needed to produce an incumbent. This addresses the observed Noel-seven-note case in which a blind context replacement discarded the original successful repair.
- Alternative realization work shares the existing request deadline and solver-call ceiling, including tail calls. Revisions use the original grammar beam width but a bounded realization slice. These are shared upper bounds, not a claim of equal actual work between modes.
- The Viterbi session key now includes downbeat flags, effective phrase boundaries and metric ranks. This prevents early-stop convergence in one form context from being reused in a different form context. Existing candidate/initial/prefix cache inputs remain covered by the earlier context work; no new musical factor or normative rule was introduced here.
- The Ode grammar change applies an existing repeated-closing-tonic candidate filter to the later weak-held candidate extension. The lower `get_compatible_chords_for_pitch` branch already limits that case to tonic prolongation; the extension had bypassed it. This is a restoration of the bounded candidate policy, not a new prohibition in RuleEngine. Ordinary anticipation and explicit legal closing-anticipation realizations should remain positive regression controls.

## Tests inspected

`tests/test_form_benefit.py` uses actual published-score data and the real solver for the Ode cost regression, frozen-form versus comparative-form Noel case, retained Noel-seven-note incumbent, explicit boundary lock and all returned candidates' strict contextual validation. It also checks early-stop isolation for each newly keyed field. These tests were inspected, not substituted with mocked success responses by the reviewer.

## Evidence limits

The winning revised hypothesis must be reported as a supported alternative, not an independently certified analysis of the score's musical form. Lower internal cost and strict rule validity do not establish general stylistic superiority. The final report should retain corpus controls, all regressions, repeat/order effects and the wider blind-search comparison. Evidence from previous source iterations is diagnostic history and must not replace the final frozen-source results.

## Final small amendment

Reviewed `form_slice = max(1, max_plans // max(3, len(analysis.context.melody) // 4))` and its use only when slicing alternative-form realization queues. At the default Python 60-plan/32-note case this permits seven alternative realizations per hypothesis; the 50-plan/13-note Noel case retains sixteen. The initial candidate pool, retained incumbents, selected solution/context association, explicit decisions, global deadline and total solver-call ceiling remain intact. The formula is deterministic, nonzero and has no division-by-zero edge.

This reduces optional comparative work on longer inputs rather than raising a performance-test threshold or changing a musical rule. It may reduce exploration quality of an alternative form on another long melody; retaining the original incumbent prevents merely replacing it with a worse found solution. Static inspection cannot certify the latency improvement, so the failing pre-amendment 32-note run is not a successful final gate. Final timing and counterfactual evidence must come from the amended source.

The subsequent planning-bound amendment was also inspected: `plans_for_analysis(plan_limit=None)` retains the original request limit by default; only alternative forms pass `max(1, max_plans * min(16, n) // n)`. For positive input lengths this is between one and the original limit. It leaves the 50-plan/13-note case unchanged, and reduces a 60-plan/32-note alternative to a 30-plan generation request before applying its seven-realization slice. The alternative branch requires an actual supported revision, so normal empty input does not reach the division. Explicit chord plans do not enter form comparison. No request schema, musical predicate, incumbent ownership or global budget is changed. Narrowing the alternative grammar pool can change the quality/order of an explored alternative; this is an explicit bounded-search policy, not an equivalence or optimality claim. Profiling and final runtime checks remain the Orchestrator's evidence; this reviewer did not rerun them. `git diff --check` remained clean.

The added closing-anticipation regression preserves a positive explicit-plan solver/grader case. The earlier concern about the Ode guard was checked against the pre-existing lower repeated-tonic `t_cands` filter and is not an outstanding blocker. `git diff --check` produced no errors during this final source inspection. No source/test edits or benchmarks were performed by the reviewer.

## Final gate evidence inspected

- `verification/form-benefit/pytest-final.log`: **952 passed**, one warning, 496.39 seconds. The earlier failing speed run is retained as diagnostic history, not counted as a gate.
- `final-focused.log`: **40 passed**, one warning, 33.98 seconds.
- `ruff.log`: **All checks passed**. `frontend-build.log`: production build completed in 1.67 seconds with the existing large-chunk warning. `frontend-lint.log`: oxlint completed without reported errors; successful exit is recorded by the Orchestrator.
- `comparison.json`: **60 actual searches** inspected. No recorded hard violations in successful output checks. Both orders show Ode-30 at **123.35**. Noel-13 frozen-form/functions-only is **72.4** with boundaries **[3,7,10]**; full comparison is **70.4**, selects revision 1 and boundaries **[3,10]**, in both orders. This is a real selected analysis alternative, not a new label attached to an old incumbent. The native regression also validates all returned candidates with their selected contextual boundaries.

The comparison establishes the requested case-specific benefit and restores the Ode threshold under current rules/settings. It does not establish that every form revision helps, that the chosen parse is a certified textbook analysis, or that the full method universally outperforms a wider blind pool. The final handoff should use the actual installed-before control under the same current deadline, rather than attributing all historical cross-session cost changes to this patch. The reviewer read logs/results and edited this report only; searches, builds and installation were performed by the Orchestrator.
