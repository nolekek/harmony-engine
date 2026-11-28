# Tasks — закрытие текущего этапа

База f5ae64e; GREEN, владелец Orchestrator. Источники и границы: spec.md, plan.md.

## Setup и foundations

- [x] T001 Создать общую инфраструктуру .specify/ через specify init --integration none --script ps (FR-001).
- [x] T002 Адаптировать первоисточники в specs/001-form-stage-closure/spec.md, plan.md и .specify/memory/constitution.md (FR-002).

## US1 (P1): цикл Spec Kit

Независимый критерий: скрипты tasks/analyze/implement находят полные артефакты.
- [x] T003 [US1] Выполнить setup-tasks.ps1 и сформировать specs/001-form-stage-closure/tasks.md по действующему шаблону (FR-002, FR-003).
- [x] T004 [US1] Выполнить read-only analyze через prerequisites, проверить покрытие и противоречия spec.md/plan.md/tasks.md (FR-003).
- [x] T005 [US1] Выполнить implement prerequisites и проверить .gitignore, extension hooks и checklists для этой feature (FR-003).

## US2 (P1): закрытие существующей реализации

Независимый критерий: реальные регрессии, API/Golden/performance проходят;
историческая полная проверка привязана к неизменённому исходнику.
- [x] T006 [US2] Проверить verification/form-benefit/source-hashes.json, pytest-final.log, frontend-*.log и installed/summary.json, отделить исторические результаты (FR-005).
- [x] T007 [US2] Запустить существующие tests/test_form_benefit.py, test_three_modules.py, test_service.py, test_backend_api.py, test_service_cache.py, test_performance.py и Ruff (FR-004, FR-005).
- [x] T008 [US2] Проверить границы истории и портов в src/harmony/solver/viterbi.py, solver/search.py и docs/architecture/MODULE_CONTRACTS.md; записать ограничения без изменения solver (FR-006).

## Завершение

- [x] T009 Провести независимое read-only review .specify/ и specs/001-form-stage-closure/ и доказательств, записать вердикт здесь (FR-003, FR-005).
- [x] T010 Обновить handoff здесь и указатель docs/development/FORM_BENEFIT_REPORT.md; интегрировать собственный diff в D:/Harmony, повторить там prerequisites (FR-002, FR-005).

Зависимости: T001 → T002 → T003 → T004 → T005; затем T006–T008 → T009 → T010.
Параллельных редакторов нет. T006/T008 логически независимы, но выполняются
последовательно для экономии ресурсов. MVP US1, итог требует также US2/review.
Дополнительные тесты, зависимости и продуктовые изменения не запланированы.

## Команды, evidence и handoff

- git status/rev-parse/worktree list: подтверждены старое дерево D:/aitraining
  b9e8796 и актуальное D:/Harmony f5ae64e; пользователь явно выбрал D:/Harmony.
- Создан отдельный worktree 001-form-stage-closure от f5ae64e.
- specify init --here --force --non-interactive --integration none --script ps:
  успешно, без сети/новых зависимостей и копий глобальных навыков.
- setup-tasks.ps1 -Json: успешно после явного SPECIFY_FEATURE_DIRECTORY;
  FEATURE_DIR=D:/workspace/autoharmony-speckit/specs/001-form-stage-closure.
  .specify/feature.json является игнорируемым машинным указателем по шаблону CLI.

### Анализ Spec Kit (read-only, после tasks)

| Проверка | Итог |
|---|---|
| FR-001..006 | Покрыты T001; T002/T003/T010; T003/T004/T005/T009; T007; T006/T007/T009/T010; T008 |
| SC-001..003 | Покрыты T003–T005; T004; T006–T010 |
| Противоречия/дубли/неясности | 0 блокирующих; 0 существенных; новые domain entities отсутствуют |
| Constitution | Соответствует текущему запросу и AGENTS.md, новых защищённых решений нет |

Метрики: 6 FR, 3 SC, 10 задач; покрытие 100%, критических замечаний 0.
Следующий шаг implement разрешён текущим запросом; отдельное согласование не нужно.
Hooks .specify/extensions.yml и checklists/ отсутствуют; блокирующих checklist gate нет.
Implement prerequisites -Json -RequireTasks -IncludeTasks: успешно.
Ignore-политика проверена: Python/venv/cache, frontend/node_modules и dist уже исключены;
новые Docker/ESLint/Terraform/publishing инструменты задача не вводит.

### Проверка реализации и evidence

- Свежий pytest командой из plan.md: 51 passed, 1 warning, 26.18 s;
  журнал pytest.log рядом. Это реальные регрессии формы, strict всех кандидатов,
  явные решения, API, сервис/кеш, Golden/performance. Starlette/httpx deprecation
  сохранён; новые зависимости для его устранения не добавлялись.
- Свежий Ruff командой из plan.md: All checks passed; ruff.log рядом.
- Get-FileHash SHA256 для пяти записей verification/form-benefit/source-hashes.json:
  все совпали (workflow.py, viterbi.py, grammar.py, App.tsx, test_form_benefit.py).
  Продуктового diff относительно f5ae64e нет.
- Историческое evidence: verification/form-benefit/pytest-final.log — 952 passed,
  496.39 s; frontend-build.log — успешная TypeScript/Vite сборка; frontend-lint.log —
  успешный lint. В installed/summary.json Ode30=123.35, Noel13=70.4,
  browser_errors=[]; installed/hash-check.json фиксирует совпадение 5 исходников
  и 7 assets. Это не новые полные/HTTP/UI прогоны; повтор без кодовых изменений
  не требуется. Отдельного настроенного type-check Python нет.
- Контракты сверены с MODULE_CONTRACTS и текущими form/planner/workflow.
  Выборочные tests/test_form_benefit.py проверяют кандидатов с prev2/next и
  разметкой победителя. Legacy viterbi.py:407–413 берёт prev2 через один psi;
  это не полный парный фронтир. solver/search.py хранит пары и остаётся тенью.
  Нахождение результата/прохождение корпуса не доказывает полноту legacy DP.
  Переключение поискового ядра не входит в текущий FORM_BENEFIT этап.

### Независимое review

Reviewer: review_stage_closure, без владения реализацией.
Вердикт: инфраструктурный коммит 9613cd6 допустим к интеграции по представленным
материалам; блокирующих замечаний нет. Согласованы scope, constitution, требования/
задачи, переносимость feature pointer, различение свежих/исторических evidence,
отказ от обещаний точности legacy DP и сохранение нерешённых случаев.
Граница: reviewer оценивал точные артефакты и tool-evidence из контекста;
прямое чтение финального коммита и собственные проверки не состоялись — shell
ожидал разрешения и был прерван. Полный штатный scaffolding из 27 файлов
независимо не проверен. Установку CLI, diff и проверки выполнил Orchestrator.
T010 остаётся открытой до фактической интеграции и prerequisites в D:/Harmony.

### Итоговый handoff / интеграция

База: f5ae64ed6d2c35f7fbbd86978f3b1d3edf29a584.
Реализация инфраструктуры: 9613cd6; запись review: 9af6257.
Оба коммита перенесены в D:/Harmony (main) через git merge --ff-only без конфликтов.
Там выполнены check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks
с относительным SPECIFY_FEATURE_DIRECTORY и повтор без env: успешны;
FEATURE_DIR=D:/Harmony/specs/001-form-stage-closure. Это проверяет новый machine-local
pointer и не зависит от пути временного worktree. git diff f5ae64e..HEAD --check чистый.
Все 10 задач завершены, extension hooks отсутствуют. Чужой untracked
verification/audit-current/ сохранён, исходный код/публичные контракты/правила/
пороги/зависимости не менялись. Итоговые файлы: .specify/, эта feature и 10 строк
указателя в docs/development/FORM_BENEFIT_REPORT.md. Старые worktree сохранены.

Этап полезного пересмотра формы был реализован до этой сессии; эта сессия
закрыла инфраструктуру Spec Kit и подтвердила его готовность. Нового исправления
solver не заявляется. Остаются ограничения: эвристическая форма, bounded search,
нерешённые длинные Greensleeves, отсутствие гарантии точности legacy DP.
Переход на точный поиск/следующий этап требует отдельной задачи и согласования.
Review ограничен предоставленными материалами; свежий полный pytest/сборка/HTTP/UI
не повторялись без изменений кода, использованы проверенные прежние evidence.
