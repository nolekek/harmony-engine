# Refactoring Roadmap

Порядок ниже — безопасная последовательность подготовки, а не разрешение начинать рефакторинг.

1. Зафиксировать baseline: текущие API snapshots, solver/grader golden cases, plan order, diagnostics и performance measurements.
2. Ввести typed terminology и data contracts поверх существующих объектов без удаления старых entry points.
3. Отделить Analysis от planning orchestration; сохранить текущий REST adapter.
4. Выделить Harmonic Planning и отдельно измерить survival rate планов.
5. Выделить Chord Realization/входные candidate domains.
6. Спроектировать полное DP state/edge context для prev2/next semantics; сначала доказать эффект минимальными контрпримерами.
7. Свести solver и grader к единому Validation facade, не меняя rule predicates.
8. Перенести fallback в явную policy boundary и сохранить его diagnostics.
9. Только после parity review менять внутренние модули; публичные API не менять.
10. Провести staged rollout, сравнить golden outputs, затем удалить только ставшие недостижимыми adapters.

Gate каждого шага: contract tests green, отсутствие фиктивных benchmark claims, review архитектурных границ и отдельное согласование следующего шага.
