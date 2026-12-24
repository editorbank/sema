set -xueo pipefail

[ -d .venv ] || python3 -m venv .venv
[ -n "${VIRTUAL_ENV:-}" ] || source .venv/bin/activate
[ -f .venv/requirements.log ] || [ ! -f requirements.txt ] || pip install -r requirements.txt >.venv/requirements.log
[ -f .venv/requirements-dev.log ] || [ ! -f requirements-dev.txt ] || pip install -r requirements-dev.txt >.venv/requirements-dev.log

export SEMA_API_KEY="12345678901234567890123456789012"
[ ! -f cookies.tmp ] || rm -f cookies.tmp
ps -aF | grep -E '\sapp.main' | awk '{print $2}'|xargs -r kill || true

curl -f http://127.0.0.1:8080/health -s  || { python -m app.main & sleep 1; }


curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" -H "subject: vasya" -H "meta: hello" http://127.0.0.1:8080/create
exit 
curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/forget

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/forget

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify || echo OK

ps -aF | grep -E '\sapp.main' | awk '{print $2}'|xargs -r kill
