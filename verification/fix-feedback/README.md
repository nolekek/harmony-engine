# Evidence index

Accepted checks: pytest-accepted.log (944passed), ruff-final.log, frontend-final.log, frontend-lint.log, browser-result.json/browser.log, ui-feedback.png, shadow-context.json.

Final published-melody counterfactuals: compare_final.py, corpus.json, final_comparison.json, final-comparison.log, midi/. 72runs: first four controls, reverse-order full/no_feedback repeat. All successful outputs were checked with actual forward context. form_search.json/form-search.log and probe_form.py are the separate70-prefix exploration and contain negative findings.

Other comparison/golden/focused/pytest logs are intermediate diagnosis, not the accepted final result. Do not quote preliminary gains as the final result. The report in docs/development/TEXTBOOK_FEEDBACK_REPORT.md distinguishes actual benefits, wider-search controls and limitations. audit-current in the installed folder is the preserved BEFORE edition.

Run from repository root with local Python. Browser scripts use a machine-specific installed Chromium path and ephemeral uv/playwright; with_server.py manages the local backend process. No server is left running by verification. The report records installed verification separately after integration.

Installed verification: installed/pytest.log59passed; installed/browser-result.json, ui-feedback.png and real HTTP results in installed/rest-real.json. installation.json records checked code commit and copied production-asset hashes. Start-Harmony launcher target was checked; temporary local servers were stopped and both ports were free. Windows with_server.py child processes needed explicit cleanup after their wrapper stopped; installed verification used run_app.py directly and graceful Ctrl+C.
