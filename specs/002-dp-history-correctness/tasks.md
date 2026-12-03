# Tasks — DP history correctness

YELLOW, base 8007444. Ownership and acceptance: spec.md/plan.md. Reviewer is
independent and read-only; Orchestrator owns implementation and integration.

## Setup
- [x] T001 Read current sources and create isolated worktree; prepare specs/002-dp-history-correctness/spec.md and plan.md (FR-001).
- [x] T002 Run setup-tasks.ps1 and generate specs/002-dp-history-correctness/tasks.md; update constitution's obsolete feature-001-only scope under explicit user authorization (FR-003).
- [x] T003 Run analyze and implement prerequisites for specs/002-dp-history-correctness/ (FR-006).

## US1 — fixed-plan recurrence (P1)
Independent acceptance: same-domain exhaustive oracle and DP agree, including triple-history regression.
- [x] T004 Add tests/test_dp_history.py with independent exhaustive oracle, actual triple predicate and real-rule small domains; capture failing baseline (FR-001, FR-002).
- [x] T005 Replace confirmed-invalid recurrence in src/harmony/solver/viterbi.py using solver/search.py; preserve scoring/flags/traceback and injected engines, remove redundant old DP (FR-003).
- [x] T006 Check caches, initial/final cases, ties, relaxed and session policy in tests/test_dp_history.py; distinguish approximations explicitly (FR-001, FR-002, FR-003).

## US2 — Greensleeves and resource evidence (P1)
Independent acceptance: identical before/after inputs, wall-time/RSS, classified stop/failure.
- [x] T007 Add bounded benchmark specs/002-dp-history-correctness/benchmark.py and capture before.json on unchanged 8007444 (FR-004, FR-005).
- [x] T008 Run after.json, localize Greensleeves failures and fix any separate proven search defect without musical-rule changes (FR-004, FR-005).

## US3 — validation and integration (P1)
- [x] T009 Run focused/full pytest, Ruff, Golden/API/determinism/performance and record actual results in specs/002-dp-history-correctness/tasks.md (FR-006).
- [x] T010 Independent review of code and evidence with explicit reviewer-owned commands; resolve findings in owned search/tests files (FR-006).
- [x] T011 Update concise current architecture/issues pointers and this handoff; integrate into D:/Harmony and verify installed path without touching verification/audit-current/ (FR-006).

Dependencies: T001→T002→T003; T004/T007 before T005; T005→T006/T008→T009→T010→T011.
No parallel source editors. T004/T007 are independent but CPU-heavy checks are sequential.
MVP US1; completion requires US2/US3. No new dependencies.

## Evidence / handoff

Initial HEAD confirmed 8007444f25e4e6284a28c5408aace4d43bb6e93b.
Only foreign untracked directory: verification/audit-current/. Preserved.
Legacy reads prev2 via one psi parent; RuleEngine passes prev2 into melodic,
parallel-dim5 and resolution checks. Pair state retains the necessary two voicings.

## Spec Kit execution

Global speckit-tasks/analyze/implement instructions read; .specify reused.
setup-tasks.ps1 -Json resolved this feature. analyze prerequisites
`check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks` passed.
Read-only consistency: FR-001→T004/T006; FR-002→T004/T006; FR-003→T005/T006;
FR-004/005→T007/T008; FR-006→T003/T009/T010/T011. SC-001→T004/T006/T009,
SC-002→T007/T008, SC-003→T009–T011. Six FR, three SC, 11 tasks, 100% coverage;
zero critical/high conflicts. Constitution's feature-001-only restriction updated
separately before analysis under the new explicit request. No domain schema added.
implement prerequisites `-Json -RequireTasks -IncludeTasks` passed; no extension
hooks/checklists; existing Python/cache/node_modules/dist ignores retained.

## Red / fixes / focused evidence

`python -m pytest -o addopts= -q tests/test_dp_history.py` on original code:
2 failed, 8 passed, 0.78 s (red.log). Actual two-leaps predicate has A55→M60→Z65
blocked, B65→M60→Z65 allowed; initial B costs 1, A costs 0. Legacy merges at M
and falsely reports failure; exhaustive oracle returns legal B/M/Z at cost 1.
Second failure: injected initial costs 1 and 7 both returned 1 via shared cache.

Single-predecessor implementation removed. Existing pair frontier is the default;
session stagnation remains an explicit heuristic, not an optimality certificate.
Injected/scored engines do not share static/factor evaluations. Built-in strict
factors use unchanged melodic predicates per history and cached two-voicing work;
passing D43, relaxed, custom engines and relaxed-soprano use full evaluation.
Within a complete pair, first admissible lowest-prefix history dominates only
when feasible local costs are history-independent (built-in strict profile).
Bounded 8192 factor cache per solver includes complete TransitionLayer plus
invalidation on mutable engine weights/range/unison changes. No musical rule edited.

Initial correct pair implementation: 37 passed, 2 failed (speed and Noel deadline),
focused.log. First factorization: 27 passed, 1 speed failure, optimized-focused.log.
Further safe factoring/cache: 28 passed, 18.25 s, cached-focused.log, including
unchanged Golden and all speed thresholds. Failures retained, not counted as gates.

First full pytest after core fix: 965 passed, 1 warning, 313.76 s (pytest.log).
This precedes the final review amendments and is not the final-source gate.
Reviewer identified raw-symbol D43 guard as a blocker for aliases. Regression
"D-43" showed actual failure vs exhaustive success. Fixed with the same canonical
parse_chord_symbol used by the predicates. Initial-cache regression also proved
a false success after root T warmed a rich T/inversion=1 request; current/next
keys now use complete frozen Chord values. Both warm-up orders are tested.

The first review-red fixture assumed rich structured D43 has the same bass as
canonical D43. Actual unchanged required_bass_pc_for reads raw.function, unlike
parse_chord_symbol, so that fixture's success expectation was invalid. The final
test compares against the actual full validator profile and explicitly records
this pre-existing inconsistency. Likewise, no candidate-cache defect was confirmed
for that rich inversion: fresh and warmed domains are identical under the current
helper. Proposed candidate-generator change was reverted; state_generator.py has
no final diff. No musical helper or predicate was changed to make a test pass.

Greensleeves diagnosis (diagnose_greensleeves.py / greensleeves-diagnosis.json):
12 representative failure signatures from actual bounded requests; 10 complete
checks agree with the DP, including direct empty-domain proofs and independent
non-merging tree traversals of 35, 379 and 789 valid prefixes. Two deeper tree
enumerations exceeded their 3 s / 50000-prefix guard and remain INCOMPLETE.
The production pair DP completed those plans as blocked; incomplete independent
trees are not counted as agreement or as proof of impossibility.
Greensleeves18: 62 empty-domain rejections among 108 failed realized attempts;
others fail at actual hard-gated frontiers. Greensleeves36: 68 empty domains
and seven frontiers blocked at step 6 in the observed 75 attempts.
The sampled plan pool is incomplete: no globally feasible/infeasible claim.

Independent reviewer review_dp_history read exact supplied viterbi/search diff,
TransitionLayer and dependency descriptions; first canonical-symbol blocker was
fixed. Source verdict: ACCEPT CONDITIONALLY ON FINAL GREEN GATES, no remaining
source blockers in the supplied frozen text. Reviewer independently chose extra
rich/alias and cache-order checks; Orchestrator ran them. Successful commands run
by reviewer: 0 (node read aborted; sandbox shell failed setup refresh). Review is
independent reasoning on furnished source, not an independent filesystem/test run.

## Final validation and matched measurements

Fresh final gates: `python -m pytest -o addopts= -q` — **970 passed**, 1 Starlette/httpx warning, 309.36 s (`pytest-final.log`). `python -m ruff check .` — passed (`ruff.log`). Targeted review regressions —18 passed, 0.52 s (`review-green.log`). Original Golden/API/determinism/performance/negative tests unchanged and included. No configured Python type gate; frontend source unchanged, build not rerun or claimed fresh.

Benchmark command: `D:/Harmony/.venv/Scripts/python.exe specs/002-dp-history-correctness/benchmark.py --root <checkout> --output <json>`. Before root D:/Harmony at8007444; after root D:/workspace/autoharmony-dp-history. Two fresh child processes per input/mode. Same corpus and settings: workflow50 plans/4 s, fixed G7 plan without plan/deadline pruning. Parent kills at30 s or sampled RSS512 MiB; observed peak is native Windows PeakWorkingSetSize, including imports. Every child exited0, no budget kills. These two-repeat medians are descriptive, not statistical speed guarantees. Before: before.json; final after: after-final.json; after.json is the pre-review-amendment diagnostic run.

| Case | Before ms | Final after ms | Before peak MiB | After peak MiB | Result/cost |
|---|---:|---:|---:|---:|---|
| g_major_fixed | 37.36 | 46.95 | 24.73 | 24.88 | True/20.35 |
| ode_30 | 4118.45 | 3407.52 | 27.30 | 28.04 | True/123.35 |
| noel_13 | 3601.15 | 1900.72 | 26.58 | 26.95 | True/70.4 |
| greensleeves_18_extended | 3541.38 | 2874.25 | 26.41 | 26.45 | False/None |
| greensleeves_36_extended | 4002.97 | 3774.23 | 27.51 | 27.62 | False/None |

Greensleeves remains unresolved in the supplied bounded plan pool. Empty domains and independently reproduced hard-blocked frontiers are not fixed by changing DP recurrence. The new36-note run completes its bounded revision pool rather than expiring the4 s request deadline; neither result proves global infeasibility. No extra musical relaxation is authorized or introduced. No additional incorrect recurrence or cache behavior was demonstrated on these Greensleeves controls.

Reviewer final verdict: **ACCEPT for integration** on the supplied corrected source and final gate evidence, no remaining source blockers. Successful reviewer commands: **0**; own filesystem attempts failed. The Orchestrator ran all listed checks. Rich-Chord figured-bass inconsistency is explicitly retained in KNOWN_ISSUES.md as separate existing behavior.


## Installed integration / final handoff

Integration: D:/Harmony main, fast-forward from8007444 to source commit fce9af3
and evidence-hygiene commit b5d848f; no conflicts, old worktree preserved.
`git diff 8007444..HEAD --check` passed after stripping trailing whitespace from
captured failure logs; machine JSON compacted without changing values.

In D:/Harmony, with its own .venv:
- Spec Kit prerequisites -Json -RequireSpec -RequireTasks -IncludeTasks passed;
  machine-local feature pointer selects specs/002-dp-history-correctness.
- `python -m pytest -o addopts= -q tests/test_dp_history.py tests/test_backend_api.py tests/test_service.py`:
  **28 passed**, one existing warning, 3.43 s (installed-tests.log).
- The first raw-byte source check stopped before server launch because Git
  checked out the new test with CRLF. A second check verified the audited source
  raw hashes in the worktree, then exact byte equality after CRLF-to-LF conversion
  for every installed source/corpus file. Only tests/test_dp_history.py differed
  in line endings. Details: installed-hash-check.json. No executable source changed.
- Real local HTTP: own Python run_app.py --host127.0.0.1 --port<free> --no-browser;
  GET/api/health returned ok, POST/api/harmonize returned3 candidates, bestcost9.4.
  Server terminated and waited successfully. installed-http.json / installed-http-server.log.

Changed product files: solver/viterbi.py and solver/search.py only. Added18
regression/oracle cases in tests/test_dp_history.py; .specify constitution scope,
ARCHITECTURE/KNOWN_ISSUES pointers, and this feature/evidence. API signatures and
response shapes, rule predicates, musical severities/penalties, Golden fixtures,
time thresholds and dependencies remain unchanged. The wrong single-predecessor
recurrence was removed, not retained as a production fallback.

All11 tasks complete. Foreign verification/audit-current/ remains untouched and
untracked. Remaining limitations: incomplete grammar/plan pool, candidate-domain
policy and session/deadline approximations; long Greensleeves unresolved as
reported, not declared impossible. Two resource-limited independent trees remain
incomplete. Rich-Chord figured-bass inconsistency is separate; no silent musical
rule fix. Review is independent source reasoning with zero successful reviewer
commands due unavailable file runtimes; primary-agent gates are recorded above.
