# Current Architecture

Дата сверки: 2026-11-16. Это срез текущего HEAD (`b9e8796`) и не предложение изменений.

## Поток данных

`backend/api.py` принимает REST-запрос и передаёт его в `backend/service.py`. Сервис нормализует мелодию и метр, строит функциональные планы через `HarmonicGrammar`, для каждого плана запускает `ViterbiSolver`, выбирает до трёх кандидатов и экспортирует MusicXML/ASCII. При отсутствии решения используется ограниченный replanning fallback.

Внутри solver `state_generator.py` строит слой допустимых SATB-состояний. `ViterbiSolver` хранит стоимость и один индекс предшественника (`delta`/`psi`), а `RuleEngine` агрегирует вертикальные проверки, синтаксис, voice-leading, resolutions и chromatic rules. `backend/grader.py` повторно использует RuleEngine для пользовательской партитуры, но имеет отдельный orchestration и формат diagnostics. Frontend является REST-клиентом и не дублирует музыкальные правила.

## Границы текущих модулей

| Область | Текущая ответственность | Основные файлы |
|---|---|---|
| Domain | Key, Chord, Voicing, pitch, metric, modulation | `src/harmony/core/` |
| Musical/syntactic generation | Функциональная грамматика и планы | `src/harmony/syntax/grammar.py` |
| Candidate generation | SATB-кандидаты для одного среза | `src/harmony/solver/state_generator.py` |
| Optimization | DP по плану, hard gates, soft cost, diagnostics | `src/harmony/solver/viterbi.py` |
| Rules | Вертикальные и переходные предикаты | `src/harmony/rules/` |
| Service/API | Нормализация, планирование перебора, cache, fallback | `backend/service.py`, `backend/api.py` |
| Grading | Проверка готовой последовательности и педагогический отчёт | `backend/grader.py` |
| Output | MusicXML, MIDI, ASCII | `src/harmony/export/`, `backend/exporters.py` |

## Зафиксированные ограничения

- Публичные API и текущая семантика правил считаются compatibility contract.
- Strict mode отбрасывает hard violations; relaxed mode явно маркирует их.
- Планирование CFG и реализация SATB разделены и связаны перебором планов.
- NCT уже представлен отдельным rule path, но контекст и coverage требуют отдельной проверки.

Источники: `ARCHITECTURE.md`, `DECISIONS.md`, `.redteam/HANDOFF.md`, текущие исходники.
