# Agent Development System

This repository uses the main Codex agent as **Orchestrator and Integration Manager**. Role agents are specialists, not autonomous owners of protected decisions.

## Source of truth

Before planning or changing files, read and reconcile:

- `ARCHITECTURE.md`, `DECISIONS.md`, `KNOWN_ISSUES.md`;
- `docs/architecture/` and `docs/development/`;
- `.redteam/HANDOFF.md`, relevant audit reports, and evidence;
- the task, acceptance criteria, and current git status.

Do not duplicate or silently override existing documentation. Treat current public APIs, normative musical rules, approved specifications, and documented architecture as protected contracts.

## Autonomy and decision classes

Classify every task before implementation:

- **GREEN** — internal implementation, tests, documentation, or tooling that preserves approved architecture, musical semantics, and public contracts. Agents may implement, verify, review, and integrate autonomously.
- **YELLOW** — a potentially compatibility-sensitive internal change, solver/performance change, migration, or change with material regression risk but no intended contract change. Implementation may proceed, but an independent reviewer and evidence report are mandatory before integration.
- **RED** — architectural change, normative musical rule/specification change, public API/contract change, threshold change that changes acceptance semantics, or unresolved conflict in canonical documentation. Prepare an ADR proposal with alternatives and impacts, then STOP. Silence is not approval.

When uncertain, escalate to the higher class. Never infer approval from silence. The Orchestrator records the classification and the approval evidence in the task and integration reports.

## Role boundaries

- Architect proposes architecture and may assess conformance, but cannot approve an architectural change.
- Music Expert analyzes musical behavior and normative-rule impact, but cannot independently approve a rule/specification change.
- Developer implements only an approved task scope and does not self-approve.
- Test Engineer produces behavioral evidence and may reject inadequate verification, but does not approve protected semantics.
- Reviewer is independent, does not automatically modify reviewed code, and reports findings to the Orchestrator.
- The Orchestrator integrates only after required checks, reviews, and approvals are evidenced.

## Git and worktrees

Use one worktree per independent implementation task. Declare file ownership before editing; never have concurrent agents edit the same file. Keep incomplete worktrees and branches recoverable. Do not destructively clean unfinished work. Integration happens in the Orchestrator's integration worktree only after required verification.

## Required quality evidence

Run and report applicable checks, never assumed results: `pytest`, `ruff`, configured type checking, frontend build, Golden Cases, regression/API compatibility, determinism, and performance checks for solver changes. Tests must exercise real behavior and include negative/regression coverage where relevant.

Every task and report must state scope, dependencies, acceptance criteria, changed files, contract impact, commands actually run, and evidence paths.

## Protected files and semantics

Do not modify harmonizer source code, musical rules, public APIs, or approved specifications unless a separate user-approved task explicitly permits it. This repository task is infrastructure-only; do not begin the harmonizer refactoring roadmap after completing it.

## Progressive disclosure

Use `.codex/skills/` for reusable workflows. Read only the role instructions and the skill relevant to the current task, then load domain references only when needed. The musical knowledge base is not automatically loaded into every agent context.
