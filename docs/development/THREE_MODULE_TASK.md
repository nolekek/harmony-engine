# Three-module working edition

Classification: RED architecture scope explicitly approved by the user on 2026-11-26:
“доделай эти 3 модуля ... Чтобы они могли возвращать друг другу задачу на пересмотр ... одну рабочую версию ... D:\”.
This task supersedes the previous infrastructure-only restriction for these modules.

Decision: retain the existing rule engine and SATB solver; promote three cooperating components with a bounded coordinator. Analysis proposes phrase spans and cadence windows (heuristic, never certified musical truth); planning consumes these annotations; realization reports failure evidence. Planner can ask analysis for a different uncertain segmentation; realization asks planner to revise functions. Explicit user boundaries and explicit chord plans are immutable. No automatic hard-rule relaxation. The M4 exact shadow algorithm remains experimental, rather than being silently activated.

Alternatives: leave shadow disabled (does not satisfy request); enable M4 wholesale (unnecessary solver change); implement separate autonomous services (unnecessary complexity). New response annotations are additive. Existing strict-first and secondary-dominant flags remain effective. Revision limits are explicit and traced.

Owner: main agent owns analysis, workflow, pipeline/service adapters, UI, tests and launch files. Independent read-only reviewer owns the review report. Source base: eaae12f. Dependencies: current ARCHITECTURE, DECISIONS, KNOWN_ISSUES, HANDOFF, MODULE_CONTRACTS and previous M4 evidence.

Acceptance: real analysis of phrases with provenance; three components used by default; demonstrated planner→analysis and notes→planner feedback; explicit decisions retained; bounded failure without recursive loops; API and application show analysis and revision trace; regression/strict/secondary flags tested; complete runnable checkout at D:/Harmony with one launch shortcut. Preserve all old trees. Run full pytest, Ruff and TypeScript/frontend build, independent review, and live local HTTP smoke before delivery.

Evidence and integration report: docs/development/THREE_MODULE_REPORT.md. No textbook-rule corrections are included in this task.
