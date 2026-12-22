# SeMa (Session Manager) — MVP

Минимальный сервис управления сессиями по `doc/tz_sema_v0.1.md`.

## Запуск

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
export SEMA_API_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(20))')"
python -m app.main
```

## Тесты

```bash
python3 -m venv /tmp/sema-venv
/tmp/sema-venv/bin/pip install -r requirements-dev.txt
/tmp/sema-venv/bin/python -m pytest -c tests/pytest.ini -q
```

## Примечания MVP

- Хранилище: in-memory TTL+LRU на `collections.OrderedDict` + min-heap для ленивой очистки истёкших.
- `app/ratelimit.py` — заглушка (в ТЗ упомянут, но параметры лимита не заданы).
- Конфигурация валидируется при старте; при ошибке процесс завершается с кодом `2`.
