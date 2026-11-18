# Локальное закрытие теневого M4

19 ноября 2026. По явному поручению владельца ветка `codex/integration-m4-shadow` создана от `integration/m3-shadow` на `b2ba666b379053cc3deb1bf212b9d7e58fee31ff`. Проверенный коммит `aa9e531edd490f3d52916fe6a7a4dfd561e08a73` из `codex/m4-shadow-arc-cache` перенесён через `git merge --ff-only aa9e531` без конфликтов. Кодовый diff содержит только `src/harmony/solver/search.py`. Следующий коммит фиксирует материалы проверки в этом каталоге.

## Проверки и ревью

- Независимое ревью YELLOW подтвердило границы кэша и сравнило сырые метрики и parity. Условием локальной теневой интеграции было прохождение обязательных проверок. [Отчёт ревью](REVIEW.md)
- На исходной ветке M4 прошли 901 тест, Ruff, сборка frontend и 612 сравнений планов. Сохранены 176 серий первого прогона и 264 серии сравнения трёх маршрутов. [Отчёт и команды воспроизведения](REPORT.md)
- После fast-forward выполнена команда `D:/aitraining/.venv/Scripts/python.exe -m pytest -o addopts= -q tests/test_performance.py tests/test_backend_api.py tests/test_api_diagnostics.py tests/test_top3_selection.py tests/test_replanning.py tests/test_relaxed_modes.py tests/test_service_cache.py`. Прошли 46 тестов за 5,50 с с предупреждением Starlette TestClient. [Журнал прогона](integration-pytest.txt)
- `D:/aitraining/.venv/Scripts/python.exe -m ruff check . .redteam/evidence/m4/baseline.py` и `git diff integration/m3-shadow..HEAD --check` прошли.

## Контракты и следующий этап

`master` остаётся на `b9e8796`, `integration/m3-shadow` на `b2ba666`. Публичные REST и Python используют legacy. Публичный API, музыкальные правила, действующие пороги, бюджеты и fallback сохранены. Под живым дедлайном плотный REST вернул другой состав top-3. Данные этого сценария входят в исходные материалы для отдельного решения A4.

Откат оптимизации в теневой ветке — `git revert aa9e531`. Исходные рабочие деревья сохранены.
