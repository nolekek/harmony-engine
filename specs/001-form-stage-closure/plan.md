# План закрытия этапа

Класс GREEN для добавляемой инфраструктуры и доказательств. Прежняя продуктовая
задача YELLOW уже реализована и имеет независимое review. Основание: текущий запрос
и явный выбор D:/Harmony. Владелец .specify/, specs/001-form-stage-closure/ и краткого
указателя в существующем отчёте — Orchestrator; Reviewer только читает diff.
Worktree D:/workspace/autoharmony-speckit, ветка 001-form-stage-closure,
база f5ae64e. Интеграционное дерево D:/Harmony; чужой аудит сохраняется.

## Зависимости и контракты

Установленные specify-cli, глобальные C:/Users/Admin/.agents/skills/speckit-*,
D:/Harmony/.venv; AGENTS.md, ARCHITECTURE.md, DECISIONS.md, KNOWN_ISSUES.md,
.redteam/HANDOFF.md, docs/development/TESTING_STRATEGY.md, FORM_BENEFIT_TASK/REPORT/REVIEW,
verification/form-benefit. Python/FastAPI, React/TypeScript/Vite прежние.
Контракты: docs/architecture/MODULE_CONTRACTS.md и утверждённые THREE_MODULE_TASK,
TEXTBOOK_FEEDBACK_TASK, FORM_BENEFIT_TASK. Новых зависимостей нет.

## Порядок

1. Инициализировать общую инфраструктуру; constitution только из текущих ограничений.
2. Адаптировать spec/plan; выполнить setup-tasks, составить tasks.md; read-only analyze.
3. Через implement проверить prerequisites и ignore-файлы; целевые регрессии/API/Golden/
   performance и Ruff. Команды, результаты и проверку evidence сохранить в tasks.md.
4. Независимый read-only review diff, покрытия и доказательств.
5. Handoff в tasks.md; интегрировать только собственные файлы fast-forward в D:/Harmony.

## Проверки

D:/Harmony/.venv/Scripts/python.exe -m pytest -o addopts= -q tests/test_form_benefit.py tests/test_three_modules.py tests/test_service.py tests/test_backend_api.py tests/test_service_cache.py tests/test_performance.py
D:/Harmony/.venv/Scripts/python.exe -m ruff check .
Существующие полные pytest/сборку/корпус повторять только после новых кодовых
изменений или сомнения в evidence. Python type-check gate отсутствует;
историческая frontend-сборка включает TypeScript. Продуктовый код/тесты/пороги
не меняются. Откат: revert собственного коммита. Старые деревья сохраняются.

## Повторный запуск в другом checkout

В PowerShell из корня проекта один раз задайте:
`$env:SPECIFY_FEATURE_DIRECTORY='specs/001-form-stage-closure'`, затем выполните
`.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireSpec -RequireTasks -IncludeTasks`.
Штатный скрипт сохранит машинный указатель .specify/feature.json (он игнорируется Git).
Глобальные навыки остаются в общих каталогах; проектных копий speckit-* нет.
