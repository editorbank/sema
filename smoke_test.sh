set -ueo pipefail

echo "-------- environment --------"
[ -d .venv ] || python3 -m venv .venv
[ -n "${VIRTUAL_ENV:-}" ] || source .venv/bin/activate
[ -f .venv/requirements.log ] || [ ! -f requirements.txt ] || pip install -r requirements.txt >.venv/requirements.log
[ -f .venv/requirements-dev.log ] || [ ! -f requirements-dev.txt ] || pip install -r requirements-dev.txt >.venv/requirements-dev.log

clean() {
  echo "-------- clean --------"
  [ ! -f cookies.tmp ] || rm -f cookies.tmp
  ps -AF | grep -E '\sapp.main' | awk '{print $2}'|xargs -r kill  || true
}
trap 'echo "-------- Result - FAIL --------"' ERR

clean

echo "-------- run --------"
export SEMA_API_KEY="12345678901234567890123456789012"
python -m app.main &
sleep 1

call_curl="curl -fv -b cookies.tmp -c cookies.tmp"
echo "-------- Create --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" http://127.0.0.1:8080/create -H "X-User: vasya" -H "X-Meta: hello"

echo "-------- Verify last --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" http://127.0.0.1:8080/verify

echo "-------- Verify last --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" http://127.0.0.1:8080/verify

echo "-------- Forget last --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" http://127.0.0.1:8080/forget

echo "-------- Forget undefined --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" http://127.0.0.1:8080/forget -H "Cookie: X-Session=AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA;"

echo "-------- Verify undefined --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" http://127.0.0.1:8080/verify && exit 1 || true

clean
echo "-------- Result - OK --------"

