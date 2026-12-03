# Three-module working edition — 2026-11-26

## Scope and authorization

User-approved RED architecture scope is recorded in THREE_MODULE_TASK.md. Ownership: main agent implemented; independent read-only reviewer assessed. No edits to musical rule validators, severities, penalties or performance acceptance thresholds. Existing legacy entry points remain for comparison; ordinary REST and Python now enter the three-module workflow. Exact M4 shadow search is still opt-in.

Development base: eaae12f, source worktree `C:/Users/Admin/.codex/worktrees/harmony-three-modules/aitraining`, branch `codex/three-module-workflow`. Delivery/integration checkout: `D:/Harmony`. Old worktrees are retained intact.

## Behavior

1. MelodyAnalyzer normalizes events through the existing entry-point profile, proposes phrase spans from long notes, four-bar grouping and repeated interval motifs, groups adjacent phrases into tentative larger sections, and provides cadence windows. Annotations have provenance. All pitches and durations are retained; explicit true/false boundaries, including the alias, are preserved.
2. FunctionalHarmonyPlanner consumes analysis. Cadence windows softly favor tonic/dominant phrase endings and dominant preparation, while retaining the existing legal function vocabulary. Public injected grammars are adapted through generate_plans.
3. The existing SATB solver realizes plans with unchanged rule validators. Failed plans return blocker diagnostics. The coordinator first repairs functions, then requests another analysis hypothesis if no notes could be realized. At most three analysis hypotheses and bounded local repairs are used. Explicit chord plans are never rewritten. REST creates request-local solver and grammar instances.

REST responses add analysis, module_trace and search_status. The UI shows phrase note ranges and readable module handoffs. Hard constraints are not silently relaxed. Explicit relaxation first runs strict search. Request cache keys include the complete request, including explicit boundaries.

## Checks and evidence

- Independent review: THREE_MODULE_REVIEW.md. Initial findings were corrected; final recommendation is integration after successful full suite/build/local launch.
- `D:/aitraining/.venv/Scripts/python.exe -m pytest -o addopts= -q tests/test_three_modules.py tests/test_service.py tests/test_backend_api.py tests/test_service_cache.py tests/test_relaxed_modes.py tests/test_chromatic5_diagnostics.py`: 44 passed.
- `... -m pytest -o addopts= -q tests/test_no_soprano_filters.py tests/test_three_modules.py tests/test_replanning.py`: 25 passed after changing the repair order.
- `tests/test_long_lines.py` and `tests/test_performance.py`: 10 passed with unchanged thresholds and GOLDEN_BENCHMARKS. A combined diagnostic run also included the then-unupdated six-note snapshot; that one assertion failed until the reviewed snapshot update below.
- `... -m ruff check .`: passed. `git diff --check`: passed.
- Frontend: `pnpm build` (TypeScript plus Vite) passed. Vite warns about the pre-existing large OSMD bundle.
- Full suite and installed-app checks: final outcome will be appended after completion. `full-pytest.txt` is the final full-run log. Earlier incomplete full runs were stopped to correct review/regression findings; they are not counted as passing checks.
- Dependency preparation: npm ci was inapplicable (repository has pnpm-lock.yaml); npm install/build succeeded, followed by rebuilding with the repository pnpm lock. An offline pnpm attempt lacked cached tarballs; the subsequent pnpm build resolved the locked dependencies online and succeeded. Generated npm package-lock was removed. Python runtime requirements are frozen from the tested environment, excluding its editable D:/aitraining package, into the delivery folder.

## Reviewed behavior difference

For C-major melody [60,62,64,65,67,69], the form-aware route chooses T–II6–VI–S6–III–VI, cost 59. The retained legacy route chooses T–II6–T–S6–III–VI, cost 61. An explicit RuleEngine pass over every transition reported zero hard violations in each. The regression now freezes the new choice and separately asserts the original legacy sequence. All negative final-VI and legal-predecessor checks remain. This is a choice between allowed solutions, not a weakened rule.

The reanalysis-success regression uses a controlled single-phrase grammar and the real SATB solver: repeated motif initially creates a speculative split; planner requests reanalysis; revised segmentation yields a realized seven-note plan. This verifies the feedback mechanism, not general musical quality.

## Limits and recovery

Form is a heuristic hypothesis, not a certified analysis of every piece. Cadence windows rank legal full plans; this edition does not implement a separate theorem-level phrase/cadence solver. Search has finite attempts and cooperative checks between expensive operations; a single grammar/solver call can overrun the deadline. Budget expiry is distinguished from failure to find a plan. The previously audited textbook exceptions have not been corrected in this architectural task.

Changed product files: form.py, workflow.py, contracts.py, pipeline.py, syntax/planner.py, backend/service.py, backend/api.py, frontend App and useHarmonizer; two test files; launch files and documentation. Canonical architecture/governance documents formerly present only as untracked files in D:/aitraining were copied unchanged (apart from the new dated pointers in canonical tracked docs) so the delivered project contains its instructions and design context.

Delivery contains source, its own .venv, built frontend, launch scripts, pinned runtime requirements and reference/brigade.pdf. To recover the old implementation, use one of the preserved original worktrees; no old directory was deleted, moved or cleaned. No remote push or publication was performed.

## Final development gates

Full suite: 915 passed, one Starlette/httpx deprecation warning, 378.87 seconds. Full log: full-pytest.txt. After the full run, restored the old direct-service support for Key-like objects in the new adapter; 31 focused module/service/API/cache tests passed, a direct Key-object request succeeded, Ruff and diff checks passed. No validator or solver changes followed the full run. Final frontend build with pnpm and the repository lock passed. Independent final review found no remaining blockers, subject to installed launch verification.

## Installed integration verification

Integration checkout D:/Harmony has an independent Git repository (main) and its own virtual environment. Source implementation commit e7b15c3 was fetched locally after review and development checks. Built frontend was copied from the verified pnpm build. Runtime requirements exclude the old editable package; runtime imports resolve to this folder. The textbook was copied into reference/brigade.pdf.

From D:/Harmony: `.venv/Scripts/python.exe -m pytest -o addopts= -q tests/test_three_modules.py tests/test_service.py tests/test_backend_api.py` passed 24 tests; `.venv/Scripts/python.exe -m ruff check .` passed. Server launched with this folder's Python and run_app.py on 127.0.0.1:8765. Live /api/health and /api/harmonize succeeded; response included real phrase spans, function plan, SATB, MusicXML and module trace. See verification/http-smoke.json and installed-tests.txt.

Headless Playwright used the rendered interface: clicked the actual harmonization button, received a successful API result, opened the handoff details, checked SVG notation and nonempty trace, and observed zero page errors. Screenshot: verification/three-modules.png; machine-readable result: verification/ui-check.json. This was a UI/runtime check, not a listening test.

Launch shortcut D:/Гармонизатор.lnk points to D:/Harmony/Start-Harmony.cmd. The launcher invokes this folder's .venv Python and sets its working directory to this folder. App attachment registration does not accept independent repositories; no successful chat-worktree reattachment is claimed. The D:/Harmony folder is nevertheless the delivered standalone installation. Previous working trees remain recoverable; no remote operations were performed.
