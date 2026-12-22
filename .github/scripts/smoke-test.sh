#!/usr/bin/env bash
# Smoke test of the live site from the deploy workflow (spec Phase 5 task 1, ADR 0027):
#   1. GET /healthz over public HTTPS, with the certificate checked: DNS, Caddy, TLS, the API process.
#   2. Log in as the smoke-test user: PostgreSQL and Redis.
#   3. GET /api/v1/clients with the token: one authenticated call. It reads only.
#
# Needs APP_HOST, SMOKE_EMAIL and SMOKE_PASSWORD (secrets of the environment prod).
# The log is public. Only HTTP status codes and curl's exit codes are printed: no host name (it contains
# the server's IP), no response, no token. The password and the token go to curl through files that only
# this user can read, never as arguments.
# Tested with stand-ins by `make deploy-workflow-test`.
set -euo pipefail
umask 077

fail() {
  echo "smoke-test: FAIL: $*" >&2
  exit 1
}

for name in APP_HOST SMOKE_EMAIL SMOKE_PASSWORD; do
  [[ -n ${!name:-} ]] || fail "$name is empty: set it as a secret of the environment prod"
done
[[ $APP_HOST =~ ^[a-z0-9.-]+$ ]] || fail "APP_HOST must be a host name only, without https:// or a path"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
body="$work/body"

# request <path> [curl options]: the response goes to $body, the status code to $code.
request() {
  local path="$1" rc=0
  shift
  : >"$body"
  code="$(curl --silent --proto '=https' --max-time 15 --output "$body" --write-out '%{http_code}' \
    "$@" "https://${APP_HOST}${path}" 2>/dev/null)" || rc=$?
  if ((rc != 0)); then code="none, curl exit code $rc"; fi
}

for attempt in {1..10}; do
  request /healthz
  if [[ $code == 200 && "$(<"$body")" == '{"status":"ok"}' ]]; then break; fi
  echo "smoke-test: /healthz attempt $attempt: HTTP $code"
  ((attempt < 10)) || fail "/healthz does not answer"
  sleep 3
done
echo "smoke-test: OK   /healthz"

jq -n '{email: env.SMOKE_EMAIL, password: env.SMOKE_PASSWORD}' >"$work/login.json"
request /api/v1/auth/login --header 'Content-Type: application/json' --data "@$work/login.json"
case "$code" in
  200) ;;
  401) fail "login refused (HTTP 401): the smoke-test user does not exist or SMOKE_PASSWORD is wrong" ;;
  *) fail "login: HTTP $code" ;;
esac
token="$(jq -r '.access_token // empty' "$body" 2>/dev/null)" || token=""
[[ -n $token ]] || fail "login: the response has no access token"
echo "smoke-test: OK   login"

printf 'Authorization: Bearer %s\n' "$token" >"$work/auth-header"
request /api/v1/clients --header "@$work/auth-header"
[[ $code == 200 ]] || fail "GET /api/v1/clients with the token: HTTP $code"
jq -e 'type == "array"' "$body" >/dev/null 2>&1 || fail "GET /api/v1/clients: the response is not a JSON list"
echo "smoke-test: OK   authenticated GET /api/v1/clients"
echo "smoke-test: passed"
