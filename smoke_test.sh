set -ueo pipefail

echo "# environment ..."
[ -d .venv ] || python3 -m venv .venv
[ -n "${VIRTUAL_ENV:-}" ] || source .venv/bin/activate
[ -f .venv/requirements.log ] || [ ! -f requirements.txt ] || pip install -r requirements.txt >.venv/requirements.log
[ -f .venv/requirements-dev.log ] || [ ! -f requirements-dev.txt ] || pip install -r requirements-dev.txt >.venv/requirements-dev.log

clean() {
  echo "# clean ..."
  [ ! -f cookies.tmp ] || rm -f cookies.tmp
  ps -AF | grep -E '\sapp.main' | awk '{print $2}'|xargs -r kill  || true
}

clean
echo "# run ..."
export SEMA_API_KEY="12345678901234567890123456789012"
export SEMA_VERIFY_OUTPUT='cookie_and_header'
#export SEMA_FORGET_OUTPUT='cookie'
python -m app.main &

sleep 1
#wait $! || true
echo "# Create ..."
curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" -H "X-User: vasya" -H "X-Meta: hello" http://127.0.0.1:8080/create
echo "# Verify last ..."
curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify
echo "# Verify last ..."
curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify
echo "# Forget last ..."
curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/forget
echo "# Forget undefined ..."
curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/forget -H "Cookie: X-Session=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA;"
echo "# Verify undefined ..."
curl -fD- -b cookies.tmp -c cookies.tmp  -H "X-Api-Key: $SEMA_API_KEY" http://127.0.0.1:8080/verify && exit 1 || true

clean

echo "Result - OK"

