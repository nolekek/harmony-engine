# Audit Findings and Current Status

## Источники предыдущего аудита

Основные результаты найдены в `.redteam/AUDIT_2026-11-13.md`, `.redteam/architecture-audit.md`, `.redteam/solver-audit.md`, `.redteam/rules-audit.md`, `.redteam/backend-audit.md`, `.redteam/HANDOFF.md`, `.redteam/REMEDIATION_PLAN.md` и evidence JSON. Историю решений и уже закрытых волн дополняют `TASK_LOG.md`, `KNOWN_ISSUES.md`, `DECISIONS.md`.

## Сверка шести тезисов

| Тезис | Статус на текущем HEAD | Основание |
|---|---|---|
| Неполное состояние DP из-за `prev2_voicing` | **Подтверждено как архитектурное ограничение** | `viterbi.py` восстанавливает `prev2_v` через единственный `psi[t-1][i]`; история не является частью состояния. `RuleEngine.validate` принимает контекст, но DP не хранит все эквивалентные истории. Нужны контрпримеры, чтобы доказать наблюдаемую потерю оптимума. |
| Отсутствие `next_voicing` в отдельных расчётах | **Подтверждено** | Grader передаёт `next_voicing`; solver при переходах передаёт `prev2_voicing`, но не `next_voicing`. Значит FOREIGN_TONE и forward-контекст различаются по путям. В `voice_leading.py` есть fallback-поведение при отсутствии обоих контекстов. |
| Противоречия early stopping | **Подтверждено как контрактный риск** | `ViterbiSolver` имеет session-level early stop, возвращающий `is_success=False` с сообщением о сходимости; service имеет отдельный `early_stop_threshold` после трёх решений и не проверяет все планы. Нужен тест порядка планов и качества top-3 для установления пользовательского эффекта. |
| Несогласованность hard/soft constraints | **Частично подтверждено** | `DECISIONS.md` задаёт strict `+∞`/relaxed penalty, но generator предварительно фильтрует кандидатов, solver повторно фильтрует hard violations и имеет исключения для soprano/unisons, а grader использует собственный orchestration. Нужна матрица эквивалентности solver/grader/relaxed paths; не делать вывод о музыкальной ошибке без неё. |
| Неполная проверка аккордов в Grader | **Требует дополнительных тестов; не объявляется доказанным** | Grader проверяет initial slice через `validate_voicing`, последующие slices через `validate`, передаёт chord list и `next_voicing`. Однако возможны расхождения при неполном/несовпадающем списке chords и boundary-контексте. Нужны mutation/negative tests на каждый обязательный factor, inversion и chord-index mismatch. |
| Эвристический fallback CFG | **Подтверждено как architectural debt, не исправляется здесь** | Service запускает `_replanning_candidates`, когда CFG plans отсутствуют или все micro-infeasible. Это bounded эвристический fallback, а не единая совместная CFG+SATB оптимизация. Уже зафиксировано как KI-002/D-004. |

## Не смешивать с закрытыми выводами

Внешнее замечание о трактовке D43 не принимается автоматически: `DECISIONS.md` фиксирует действующий internal contract. Закрытые волны по API validation, cache, monkey-patching, T→VI и diagnostics не переоткрываются этой сверкой.
