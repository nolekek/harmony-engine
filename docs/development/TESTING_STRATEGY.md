# Testing Strategy

## До рефакторинга

Собрать baseline pytest/ruff/build, API response snapshots, golden SATB sequences, deterministic plan ordering и performance samples. Результаты должны иметь дату и commit, а не быть заявлены без запуска.

## Обязательные тестовые матрицы

- DP history: два пути с одинаковым single-best predecessor, но разным `prev2`/next context; сравнить optimum и diagnostics.
- Forward context: solver vs grader на FOREIGN_TONE и melodic-resolution cases с последним/первым срезом.
- Early stop: полный перебор против каждого stopping policy; проверить `is_success`, top-3 и отсутствие ложного «converged failure».
- Hard/soft parity: одинаковые cases через generator, solver, RuleEngine и grader; strict/relaxed/unison/soprano flags.
- Grader completeness: missing factor, wrong inversion, foreign tone, chord-list length mismatch, boundary context и duplicate diagnostics.
- CFG fallback: plan absent, plan micro-infeasible, fallback success/failure; проверять provenance и честные diagnostics.

## Правила интерпретации

Отсутствие контрпримера не закрывает архитектурный риск. Passing тесты подтверждают только заявленный scope. Любая смена поведения должна иметь regression fixture и explicit approval.
