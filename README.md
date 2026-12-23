# SeMa — MVP

Сервис управления сессиями по ТЗ версии 0.2. Хранилище — `collections.OrderedDict`
(LRU) + `heapq` (ленивая очистка истёкших), как согласовано.

## Запуск

    pip install -r requirements.txt
    SEMA_API_KEY=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))") python3 -m app.main

Минимальный цикл (дефолтная конфигурация: create INPUT=header/OUTPUT=cookie,
verify INPUT=cookie/OUTPUT=header, forget INPUT=cookie):

    # создать сессию
    curl -i -H "X-Api-Key: $KEY" -H "subject: vasya" -H "meta: hello" http://127.0.0.1:8080/create
    # проверка (куку вернёт Set-Cookie; проще для MVP: header-вариант ниже)
    ...
    # для удобства ручной проверки поднимите с INPUT=header у verify:
    SEMA_VERIFY_INPUT=header SEMA_VERIFY_OUTPUT=body_json ...

## Конфигурация

Все переменные описаны в разделе 4 ТЗ. Фатальная ошибка конфигурации —
выход с кодом 2, в stderr печатается причина.

## Тесты

    pip install -r requirements.txt -r requirements-dev.txt
    pytest tests/

`tests/test_storage.py` и `tests/test_config.py` работают на чистом Python;
интеграционные требуют aiohttp.

## Структура

    app/config.py          чтение окружения, валидация, предупреждения
    app/main.py            сборка приложения, маршруты, run()
    app/metrics.py         счётчики и рендер Prometheus
    app/storage/base.py    интерфейс хранилища
    app/storage/memory.py  TTL+LRU (OrderedDict + heapq)
    app/handlers/          create, verify, forget, health, metrics
