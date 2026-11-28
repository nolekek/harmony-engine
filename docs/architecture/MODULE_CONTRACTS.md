# Module Contracts

> Implementation update, 2026-11-29: the coordinator retains each solution with its generating analysis, compares at most two diagnostic-supported alternatives and returns candidates from the winning form. Worse alternatives do not discard incumbents; ties retain the earlier context. Extra planning/realization on long alternatives is bounded separately within the unchanged overall request ceilings. See `docs/development/FORM_BENEFIT_REPORT.md`.

> Current implementation update, 2026-11-27: `RevisionRequest` carries step, rule IDs, requested action, explanation and failed chord plan. `AnalysisContext` carries phrase spans, cadence windows, section spans and relative metric rank. Explicit decisions stay locked. Missing initial plans alone do not justify inventing a boundary revision. See `docs/development/TEXTBOOK_FEEDBACK_TASK.md`.


Документ фиксирует ожидаемые границы перед рефакторингом.

## Analysis

Вход: текущий request payload. Выход: нормализованные события и контекст. Не должен вызывать Viterbi или менять chord rules.

## Planning

Вход: `AnalysisContext`. Выход: детерминированный поток `HarmonicPlan` с provenance. Планировщик обязан различать «план не построен» и «план построен, но realization infeasible».

## Realization

Вход: один `ChordIntent` и локальный контекст. Выход: candidate domain или диагностированная пустота. Генерация не должна молча заменять hard constraint soft penalty.

## Optimization

Вход: полный план, domains, context и policy flags. Выход: оптимальная candidate или failure diagnostics. Все контекстные поля переходной проверки должны быть доступны из состояния/edge evaluation, а не восстанавливаться случайным single-best predecessor.

## Validation

Один фасад должен быть пригоден и для solver, и для grader: одинаковые rule ids, severity, hard/soft semantics и boundary context. Формат педагогического отчёта остаётся адаптером backend.

## Compatibility

Текущие `ViterbiSolver`, `RuleEngine`, `grade_satb_solution`, REST schemas и export payloads считаются внешними контрактами. Любое изменение — только через adapter, regression fixtures и отдельное согласование.
