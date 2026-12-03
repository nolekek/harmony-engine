# Autonomous Agent System

This repository's Codex workflow is defined by `AGENTS.md`, `.codex/config.toml`, role definitions in `.codex/agents/`, reusable skills in `.codex/skills/`, and templates in `templates/`.

## Governance

GREEN work may be implemented and integrated after applicable verification. YELLOW work requires an independent review and evidence report. RED work requires an ADR proposal and explicit human approval before changing architecture, normative musical rules/specifications, public APIs, or protected thresholds/contracts. Silence never counts as approval.

The Orchestrator owns classification, task decomposition, worktree coordination, final verification, and integration. Specialist agents provide evidence within their roles and cannot approve their own protected decisions.

## Worktrees and ownership

Create one worktree for each independent implementation task. Record owned files in the task. Do not concurrently edit the same file. Integration occurs only from a completed worktree after checks and required review. If work is incomplete, retain the worktree and branch and document the handoff; never delete it as cleanup.

## GitHub protections

`.github/CODEOWNERS` and the pull-request template identify required human review areas. Repository administrators must enable branch protection/rulesets on the protected branch with required CI, required CODEOWNER review, dismissal of stale approvals, and no direct pushes. These settings cannot be fully enforced by committed files alone; verify them in GitHub repository settings.

## Verification

The baseline is `pytest` and `ruff check .`. Add configured type checks, frontend builds, Golden Cases, regression/API compatibility, determinism, and solver performance checks when applicable. Reports must contain commands actually executed and evidence; generated or historical counts are not proof of current success.

## Using the system in Codex

Start with a task using `templates/engineering-task.md`. Ask the Orchestrator to classify it and assign owned files/worktrees. Invoke the relevant skill and role agent. For YELLOW, request an independent `reviewer` pass before integration. For RED, request an ADR proposal and wait for explicit approval. Finish with implementation, test, review, and integration reports. This infrastructure task does not authorize harmonizer refactoring.
