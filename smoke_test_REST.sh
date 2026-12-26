set -ueo pipefail

echo "-------- environment --------"
[ -d .venv ] || python3 -m venv .venv
[ -n "${VIRTUAL_ENV:-}" ] || source .venv/bin/activate
[ -f .venv/requirements.log ] || [ ! -f requirements.txt ] || pip install -r requirements.txt >.venv/requirements.log
[ -f .venv/requirements-dev.log ] || [ ! -f requirements-dev.txt ] || pip install -r requirements-dev.txt >.venv/requirements-dev.log

clean() {
  echo "-------- clean --------"
  ps -AF | grep -E '\sapp.main' | awk '{print $2}'|xargs -r kill  || true
}
trap 'echo "-------- Result - FAIL --------"' ERR

clean

echo "-------- run --------"
export SEMA_API_KEY="12345678901234567890123456789012"
export SEMA_CREATE_METHOD="POST"
export SEMA_CREATE_PATH="/session"
export SEMA_CREATE_INPUT="body_json"
export SEMA_CREATE_OUTPUT="body_json"

export SEMA_VERIFY_METHOD="PATCH"
export SEMA_VERIFY_PATH="/session"
export SEMA_VERIFY_INPUT="body_json"
export SEMA_VERIFY_OUTPUT="body_json"

export SEMA_FORGET_METHOD="DELETE"
export SEMA_FORGET_PATH="/session"
export SEMA_FORGET_INPUT="body_json"
export SEMA_FORGET_OUTPUT="none"

python -m app 1>&2 2>>app.log &
sleep 1

call_curl="curl -fsv "

echo "-------- Create --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" "http://127.0.0.1:8080/session" -X POST   -H "Content-Type: application/json" -d '{"X-User": "vasya"}' -o create_out.tmp
jq '{"X-Session": ."X-Session"}' create_out.tmp >session.tmp || cp create_out.tmp session.tmp

echo "-------- Verify last --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" "http://127.0.0.1:8080/session" -X PATCH  -H "Content-Type: application/json" -d @session.tmp -o verify_out_1.tmp

echo "-------- Verify last --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" "http://127.0.0.1:8080/session" -X PATCH  -H "Content-Type: application/json" -d @session.tmp -o verify_out_2.tmp

echo "-------- Forget last --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" "http://127.0.0.1:8080/session" -X DELETE -H "Content-Type: application/json" -d @session.tmp

echo "-------- Verify last --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" "http://127.0.0.1:8080/session" -X PATCH  -H "Content-Type: application/json" -d @session.tmp && exit 1 || true

echo "-------- Forget undefined --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" "http://127.0.0.1:8080/session" -X DELETE -H "Content-Type: application/json" -d '{"X-Session": "____________UNREGISTRED_SESSION____________"}'

echo "-------- Verify undefined --------"
$call_curl -H "X-Api-Key: ${SEMA_API_KEY}" "http://127.0.0.1:8080/session" -X PATCH  -H "Content-Type: application/json" -d '{"X-Session": "____________UNREGISTRED_SESSION____________"}' && exit 1 || true

clean
echo "-------- Result - OK --------"

