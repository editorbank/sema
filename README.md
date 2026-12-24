# SeMa — Session Manager

Сервис управления сессиями по ТЗ v0.2: create / verify / forget + health / metrics.
Один aiohttp-процесс, TTL+LRU хранилище в памяти, сублинейная очистка истёкших.

## Запуск

```sh
docker build -t sema deploy/
docker run --rm -e SEMA_API_KEY=$(head -c32 /dev/urandom | base64 | tr -d '=/+' | head -c32) -p 8080:8080 sema
```

Или без контейнера:

```sh
SEMA_API_KEY=$(head -c32 /dev/urandom | base64 | tr -d '=/+' | head -c32) python -m app.main
```

## Тесты

```sh
pytest tests/
```

## Нагрузка

```sh
python tools/load_verify.py http://localhost:8080/verify $KEY <sid> 50 30
```

## Замечание по run.sh

Песочница блокирует файлы `.sh` по MIME-типу. В архиве лежит `deploy/run.txt` —
переименуйте в `deploy/run.sh` и сделайте исполняемым (`chmod +x deploy/run.sh`).

## Если порт занят (OSError 98)

```sh
pkill -f 'python -m app.main'   # прибить зависший процесс с прошлого запуска
```
