# SeMa — (Se)ssions (Ma)nager

Сервис управления сессиями (MVP) по ТЗ версии 1.0 (`doc/sema_tz_v1.0.md`). Хранилище —
`collections.OrderedDict` (LRU) + `heapq` (очистка истёкших в `put`).

## Запуск

    pip install -r requirements.txt
    SEMA_API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))") python3 -m app.main

Минимальный цикл (дефолтная конфигурация: create INPUT=header/OUTPUT=cookie_and_header,
verify INPUT=cookie/OUTPUT=cookie_and_header, forget INPUT=cookie/OUTPUT=cookie):

    # создать сессию (кука X-Session с Max-Age=300, заголовки X-User и X-Meta)
    curl -i -c cookies.tmp -H "X-Api-Key: $SEMA_API_KEY" -H "X-User: vasya" -H "X-Meta: hello" http://127.0.0.1:8080/create
    # проверить сессию (обновлённая кука X-Session с Max-Age=300, заголовки X-User и X-Meta)
    curl -i -b cookies.tmp -c cookies.tmp -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify
    # отозвать сессию (204 + сброс куки)
    curl -i -b cookies.tmp -c cookies.tmp -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/forget

Для ручной проверки в формате JSON:

    SEMA_VERIFY_OUTPUT=body_json ...

Один путь можно использовать для разных операций с разными методами, например:
`POST /session` (create), `PUT /session` (verify), `DELETE /session` (forget) — при
условии, что пары `(метод, путь)` не повторяются.

## Конфигурация

Все переменные и их допустимые значения описаны в разделе 4 ТЗ. Фатальная ошибка
конфигурации — выход с кодом 2, в stderr печатается причина.

## Тесты

    pip install -r requirements.txt -r requirements-dev.txt
    pytest tests/

`tests/test_storage.py` и `tests/test_config.py` работают на чистом Python;
интеграционные требуют aiohttp. Smoke-сценарий: `smoke_test.sh`.

## Структура

    app/config.py          чтение окружения, валидация, предупреждения
    app/main.py            сборка приложения, маршруты, run()
    app/metrics.py         счётчики и рендер Prometheus
    app/storage/base.py    интерфейс хранилища
    app/storage/memory.py  TTL+LRU (OrderedDict + heapq)
    app/handlers/          create, verify, forget, health, metrics
    doc/changelog.md       история версий
