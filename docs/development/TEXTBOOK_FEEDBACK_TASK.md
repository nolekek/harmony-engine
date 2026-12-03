# Textbook corrections and diagnostic-directed musical analysis

Decision class RED. Explicit approval: user requested on 2026-11-26 to fix the four audited textbook rules and complete form analysis and feedback driven by concrete failures, delivered in D:/Harmony. This is the separate authorized musical/architectural task required by AGENTS. No inference from silence.

Sources/dependencies: ARCHITECTURE, DECISIONS, KNOWN_ISSUES, HANDOFF, MODULE_CONTRACTS, TESTING_STRATEGY, prior THREE_MODULE reports, D:/Harmony/verification/audit-current/REPORT.md and reference/brigade.pdf (printed pp.14,56,93,120). Base b25d95d. Old audit evidence is retained without edits in the installed folder.

Alternatives: blanket relaxations (rejected); logging retries without evidence (rejected); narrow context-aware exceptions and structured, bounded revisions (selected). Public request/response changes are additive only. Explicit keys, pitches, rhythm, boundaries and chord plans are retained. No automatic relaxed mode or changed test thresholds.

Implementation ownership in this single feature worktree: rule specialist owns src/harmony/rules/**, docs/BRIGADE_RULES.md and tests/test_textbook_context.py. Main agent owns analysis/form/workflow, context plumbing in solver/core/grader, UI, other tests, benchmarks and integration report. Neither edits the other's files without agreement. Reviewer is read-only and independent.

Acceptance: four narrow exceptions with positive and negative coverage; generator/solver/grader carry the required context; analysis uses metric, melodic/cadential and repetition evidence; larger sections have meaningful evidence and are consumed; feedback contains offending event, rule IDs and requested action and causes a targeted revision without removing unrelated boundaries; no repeated equivalent hypotheses; prove counterfactual benefit on published melody excerpts under equal search parameters, with source notes and both traces saved. Report any failure to meet this, never fabricate success. Full pytest/Ruff/frontend/type/Golden/determinism/performance evidence and independent review required before integration into D:/Harmony. Old worktrees and audit preserved.

Integration report: docs/development/TEXTBOOK_FEEDBACK_REPORT.md. Review report: TEXTBOOK_FEEDBACK_REVIEW.md. The older contracts/proposals are historical where this explicitly approved decision supersedes them.
