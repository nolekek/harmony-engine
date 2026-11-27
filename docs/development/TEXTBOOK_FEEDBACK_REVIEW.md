# Independent review — textbook context and directed revisions

Date: 2026-11-27. Scope: working diff from b25d95d in the feature worktree. Reviewer is independent and read-only for implementation files. This document is the reviewer's only owned output.

## Status

**Recommendation: accept integration of the approved task.** No remaining blocker was identified in the reviewed source or final evidence. The feature worktree and installed `D:/Harmony` both resolve to runtime commit `6a8bb43`. The final full-suite log reports 944 passed (one Starlette warning, 139.46 seconds), and the complete frozen comparison was inspected. Final Ruff, diff, frontend and installed-app evidence is listed below. Earlier failed runs are diagnostic history, not successful gates. The user has explicitly authorized the RED musical/architectural task; no further approval is requested by this review. This recommendation does not certify the whole textbook or guarantee musical improvement on every melody.

## Sources and contracts inspected

TEXTBOOK_FEEDBACK_TASK.md; prior architecture/contracts and audit context; current rule, form, workflow, planner and grammar diffs; solver candidate/static/prefix context caches; grader; focused negative/positive tests; prior published-melody audit and current comparison scripts. Textbook exceptions are anchored to printed pages 14, 56, 93 and 120. The passing D43 fixture is the corrected complete dominant, rather than the old audit's incomplete vertical.

## Findings addressed during review

1. **P1: ordinary grammar prematurely rejected corrected cases.** The original diff updated validators but still removed K64 on a weak beat and soprano-IV D43 before realization. Grammar now carries relative metric ranks through candidate/beam/template paths and its cached transition predicate, defers full D43-context verification to the engine, and includes ordinary planner/solver regression cases.
2. **P1: optional chord annotations crashed the grader.** `grade_satb_solution` with three voicings and `chords=None` raised IndexError in the new previous-chord lookup. The new length guard preserves the optional annotation contract.
3. **P2: 4/2 lost its secondary strong beat.** The new metric rank initially returned equal ranks for beats three and four despite the existing downbeat contract. The explicit `(4,2): (3,1,2,1)` pattern fixes this regression.
4. **P2: targeted patches could be discarded before evaluation.** Early form revision replaced the queue after a few failures. Current control flow retains the base pool, appends a bounded diagnostic patch pool, and revises form only after the queue has been consumed without a solution.
5. **P2: the stated solver-call ceiling omitted tail repair.** `_replan` now accepts a remaining attempt limit and returns actual call counts. The workflow adds them to its trace counter. Equal configuration limits should still not be described as identical actual work.
6. Feedback now takes rule counts from the reported event, instead of combining unrelated later diagnostics. Failure messages no longer claim a proof of musical impossibility.

## Musical and context review

- The D43 exception verifies T–D43–T6 labels, actual ascending bass I–II–III, a complete dominant, and the seventh's upward step. Only the corresponding upper-voice unequal-fifth pair is exempted; unrelated parallel fifths remain checked.
- Relative K64 permission requires a stronger current metrical rank and a following D/D7; legacy callers without the relative context retain their old fallback.
- Anticipation requires weak time, a held next pitch and membership in the actual next chord. The generator receives the next chord; known future soprano is passed to transition validation without inventing future lower voices.
- Major D→VI permission is limited to the approved inner-leading-tone context. Missing third/incomplete or otherwise invalid VI is not made legal by this exception. Minor and outer leading-tone cases remain separately checked.
- Newly introduced next chord, previous-previous chord, soprano lookahead and metric ranks are included in the relevant candidate/static-initial/prefix cache contexts. No additional blanket relaxation was identified in the inspected rule paths.

## Form and feedback review

The analyzer combines agogic, metrical, tonal and opening-motif cues; section candidates now have explicit musical evidence and influence planning. These remain hypotheses, not a certified analysis of arbitrary musical form. Explicit boundary decisions and explicit chord plans are retained.

The functional repair provider consumes a concrete event and failed plan. Form revisions act only at a supported reported/nearby boundary and preserve unrelated boundaries. Seen-hypothesis and plan keys prevent equivalent retries. Initial grammar failure without an identified event does not currently trigger an invented form revision; this is a limitation to disclose.

The bounded repair provider's mechanical T/S6 exclusion is stronger than the original grammar's soft beam penalty. It should be documented as a repair candidate-selection policy, not claimed to be behavior-identical preservation of that soft preference.

The later source iteration makes agogic evidence require at least a metrical pulse, rather than treating an ornamental eighth after a sixteenth as a phrase close. Automatic primary boundaries also retain at least three following events. Explicit decisions remain unchanged. Local function alternatives now interleave the diagnosed event and its predecessor so one side cannot consume the entire four-alternative allowance. These are justified heuristic/search corrections, not new normative hard gates. The nonpositive alternative-limit guard and a corresponding negative regression have been added.

## Verification performed by this reviewer

No full suite or CPU benchmark was run concurrently with the main verification. Read-only commands inspected `git diff`, source files, tests and saved evidence. Lightweight Python probes confirmed the original optional-chords grader crash and the original 4/2 rank regression; both were subsequently checked in the corrected source. Candidate-function probes confirmed the original premature K64/D43 filtering before its grammar fix. No implementation or test files were edited by the reviewer.

Final evidence inspected, rather than rerun by this reviewer:

- `verification/fix-feedback/pytest-accepted.log`: **944 passed**, one Starlette deprecation warning, 139.46 seconds.
- `ruff-final.log`: **All checks passed**. `git diff --check` was also run by this reviewer against the installed checkout and produced no errors.
- `frontend-final.log`: TypeScript/Vite production build completed; existing large-chunk warning remains. `frontend-lint.log`: oxlint command completed without reported lint errors; successful exit was reported by the Orchestrator.
- Installed `D:/Harmony/verification/fix-feedback/installed/pytest.log`: **59 passed**, one warning, 2.97 seconds.
- Installed `browser-result.json`: `ok=true`, displayed analysis section, 137 trace steps, no page errors and a 17,727-byte MusicXML download. The saved `ui-feedback.png` was visually inspected.
- Installed `rest-real.json`: imported source is `D:/Harmony/src/harmony/form.py`; actual HTTP Noel-13 cost is 72.4 and Greensleeves closing-fragment cost is 30.0, matching the frozen comparison.
- The source page numbering correction is present: PDF 11/53/90/117 are one-based numbers.

The Orchestrator reports that verification servers were stopped and the launch shortcut targets the installed working copy. The reviewer did not independently start/stop servers or change runtime files.

## Evidence and reporting limits

The final counterfactual comparison must be rerun after source freeze: earlier gains cannot automatically establish behavior after queue/grammar changes. Distinguish a lower internal cost from independently demonstrated musical quality. Validate successful SATB with complete available context and the effective extended-range flag. An empty violation list on a failed search is not a validated clean result.

Synthetic benchmark rhythm corrections must be described as fixture-unit corrections, retain the negative equal-rank K64 case, and avoid unsupported claims of literal textbook transcription or human authorship. The explicit rhythm must agree with remaining measure-label comments. No acceptance-time threshold is to be changed to hide a regression.

The corrected historical fixtures now use six half notes plus a whole note, consistent with their four-bar labels; unsupported literal-transcription/author claims have been removed. Final expected-result updates must be linked to actual lawful realizations and directed repairs, not timing threshold changes. The G-major seven-note change is explained by admitted D43 soprano-seventh realizations. The later interleaving policy restores the default control's old 23.4 result; the intermediate 20.7 expectation must not be reported as the final snapshot. The repaired C-major eight-note approach may legitimately include D→D65→T; the unchanged musical negative cases and cost thresholds remain gates.

## Frozen comparison observed

Read the complete 72 records in `verification/fix-feedback/final_comparison.json` without rerunning the searches. Against the initial 50-plan route, directed feedback reduces the saved best cost for Greensleeves-18 closing two bars from 34.55 to 30.0 and Noel-13 from 73.4 to 72.4, repeated in the second order. All successful saved outputs have zero recorded hard violations under the available forward-context check. Failure rows contain no output to certify.

Important limitations: every full run retains analysis revision 0, and functions-only matches full in each saved case. Thus these data demonstrate local function-repair gains, not empirical gains from form reanalysis. The wider blind pool of 100 finds lower costs in both improved cases (27.55 and 70.4 respectively), as well as on some other fragments. The evidence does not establish superiority over a simpler enlarged search. The small nested source corpus and two orders do not establish general musical quality or statistically robust performance.

The main agent additionally reports a bounded prefix exploration (`form_search.json`): the two observed form revisions did not improve the respective results (one tie, one worse). They must not be described as positive proof of form-reanalysis benefit. Comparison against the previously installed edition also has regressions: Ode-30's saved best cost changes from 123.35 to 133.35, while Ode-15 improves from 54.85 to 47.05. These cross-edition changes combine grammar/form/rule/search changes and are not the same causal comparison as feedback enabled versus disabled on the final source. A lower internal cost is not by itself a stylistic verdict.
