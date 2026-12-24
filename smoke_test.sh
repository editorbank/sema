set +x -ueo pipefail

echo "# environment ..."
[ -d .venv ] || python3 -m venv .venv
[ -n "${VIRTUAL_ENV:-}" ] || source .venv/bin/activate
[ -f .venv/requirements.log ] || [ ! -f requirements.txt ] || pip install -r requirements.txt >.venv/requirements.log
[ -f .venv/requirements-dev.log ] || [ ! -f requirements-dev.txt ] || pip install -r requirements-dev.txt >.venv/requirements-dev.log


echo "# clean ..."
[ ! -f cookies.tmp ] || rm -f cookies.tmp
{ ps -aF | grep -E '\sapp.main' | awk '{print $2}'|xargs -r kill ; } || true

echo "# run ..."
set -x

export SEMA_API_KEY="12345678901234567890123456789012"

python -m app.main &

sleep 1

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" -H "subject: vasya" -H "meta: hello" http://127.0.0.1:8080/create

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/forget

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/forget

curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify && exit 1 || true
set +x
echo "Result - OK"

