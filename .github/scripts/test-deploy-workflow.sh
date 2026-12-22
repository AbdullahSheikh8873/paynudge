#!/usr/bin/env bash
# `make deploy-workflow-test`: ssm-deploy.sh and smoke-test.sh with stand-ins for aws, curl and sleep.
# Local only: no AWS, no GitHub, no server; a few seconds.
#
# What it proves: a wrong branch, input or secret stops before AWS is called; only "one server, Success,
# the right release live" passes; and no password, token, account ID, address or host name is printed.
# What it cannot prove: the OIDC sign-in, the role and the environment (the first real deployment).
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
t="$(mktemp -d)"
trap 'rm -rf "$t"' EXIT
mkdir "$t/bin"

cat >"$t/bin/sleep" <<'EOF'
#!/usr/bin/env bash
EOF
cat >"$t/bin/aws" <<'EOF'
#!/usr/bin/env bash
echo "$*" >>"$T/aws-calls"
case "$1 $2" in
  "ssm send-command") [[ ${CASE:-} != denied ]] || exit 254; echo 11111111-2222-3333-4444-555555555555 ;;
  "ssm list-command-invocations")
    n="$(wc -l <"$T/aws-calls")"
    case "${CASE:-}" in
      no-server) ;;
      two-servers) printf 'i-1\tSuccess\ni-2\tSuccess\n' ;;
      failed) printf 'i-1\tFailed\n' ;;
      timed-out) printf 'i-1\tTimedOut\n' ;;
      stuck) printf 'i-1\tInProgress\n' ;;
      # The first read fails, the second says InProgress: both must be survived.
      *) case "$n" in 2) exit 255 ;; 3) printf 'i-1\tInProgress\n' ;; *) printf 'i-1\tSuccess\n' ;; esac ;;
    esac ;;
  "ssm get-command-invocation")
    live="$SHA"
    [[ ${CASE:-} != wrong-release ]] || live="$OTHER"
    out="deploy: region ap-southeast-1, release $live
::error::not a workflow command
deploy: pulled 000000000000.dkr.ecr from 192.0.2.10 paynudge-192-0-2-10.sslip.io"
    case "${CASE:-}" in failed | timed-out | stuck | silent) ;; *) out+="
deploy: release $live is live: /healthz answers through Caddy (9 s)" ;; esac
    jq -n --arg out "$out" '[$out, "stderr line"]' ;;
  *) echo "aws stand-in: unexpected call: $*" >&2; exit 1 ;;
esac
EOF
cat >"$t/bin/curl" <<'EOF'
#!/usr/bin/env bash
echo "$*" >>"$T/curl-calls"
out=/dev/null
args=("$@")
for i in "${!args[@]}"; do [[ ${args[i]} != --output ]] || out="${args[i + 1]}"; done
case "${!#}" in
  https://token.invalid/*) printf '{"value":"oidc-token-value"}' ;;
  */healthz)
    [[ ${CASE:-} != down ]] || { echo "Could not resolve $APP_HOST" >&2; exit 6; }
    printf '{"status":"ok"}' >"$out"; printf 200 ;;
  */api/v1/auth/login)
    [[ ${CASE:-} != bad-login ]] || { printf 401; exit 0; }
    for a in "$@"; do [[ $a != @*login.json ]] || jq -e '.email == env.SMOKE_EMAIL and .password == env.SMOKE_PASSWORD' "${a#@}" >/dev/null || exit 1; done
    printf '{"access_token":"access-token-value"}' >"$out"; printf 200 ;;
  */api/v1/clients)
    [[ ${CASE:-} != bad-api ]] || { printf '{"detail":"access-token-value"}' >"$out"; printf 500; exit 0; }
    for a in "$@"; do [[ $a != @*auth-header ]] || grep -qx 'Authorization: Bearer access-token-value' "${a#@}" || exit 1; done
    printf '[]' >"$out"; printf 200 ;;
  *) echo "curl stand-in: unexpected call" >&2; exit 1 ;;
esac
EOF
chmod +x "$t/bin/"*

export T="$t" PATH="$t/bin:$PATH"
SHA="$(printf 'a%.0s' {1..40})"
OTHER="$(printf 'b%.0s' {1..40})"
export SHA OTHER
export GITHUB_REF=refs/heads/main AWS_DEPLOY_ROLE_ARN=arn:aws:iam::000000000000:role/paynudge-github-deploy
export ACTIONS_ID_TOKEN_REQUEST_URL='https://token.invalid/?v=1' ACTIONS_ID_TOKEN_REQUEST_TOKEN=request-token-value
export APP_HOST=paynudge-192-0-2-10.sslip.io SMOKE_EMAIL=smoke@example.com SMOKE_PASSWORD='smoke "pass" \word'
unset GITHUB_STEP_SUMMARY GITHUB_RUN_ID

bad=0
# check <name> <pass|fail> <expected text> <script> [args]; CASE and overrides come from the caller.
check() {
  local name="$1" want="$2" text="$3" script="$4" got=pass visible
  shift 4
  : >"$t/aws-calls"
  : >"$t/curl-calls"
  bash "$here/$script" "$@" >"$t/log" 2>&1 || got=fail
  # GitHub consumes ::add-mask:: lines; everything else is public.
  visible="$(grep -v '^::add-mask::' "$t/log" || true)"
  if [[ $got != "$want" ]] || ! grep -qF -- "$text" <<<"$visible"; then
    echo "FAIL $name: expected $want with '$text', got $got:"; cat "$t/log"; bad=1; return
  fi
  if grep -qE '000000000000|192.0.2.10|token-value|smoke@|\\word|^::' <<<"$visible"; then
    echo "FAIL $name: a private value or a workflow command is in the log:"; cat "$t/log"; bad=1; return
  fi
  if grep -qF -e access-token-value -e '\word' "$t/curl-calls"; then
    echo "FAIL $name: a secret was passed to curl as an argument"; bad=1; return
  fi
  if [[ $name == refused:* && -s $t/aws-calls ]]; then
    echo "FAIL $name: AWS was called"; bad=1; return
  fi
  echo "ok   $name"
}

check "deploy a SHA" pass "release $SHA is live" ssm-deploy.sh "$SHA"
grep -q -- "--parameters Release=$SHA --timeout-seconds 60" "$t/aws-calls" || { echo "FAIL: command arguments"; bad=1; }
check "roll back with previous" pass "release $SHA is live" ssm-deploy.sh previous
check "refused: short SHA" fail "full 40-character" ssm-deploy.sh abc1234
check "refused: latest" fail "full 40-character" ssm-deploy.sh latest
check "refused: shell text after a SHA" fail "full 40-character" ssm-deploy.sh "$SHA; id"
check "refused: second line" fail "full 40-character" ssm-deploy.sh "$SHA"$'\n'id
check "refused: no argument" fail "usage" ssm-deploy.sh
GITHUB_REF=refs/heads/other check "refused: another branch" fail "main only" ssm-deploy.sh "$SHA"
AWS_DEPLOY_ROLE_ARN="" check "refused: role secret missing" fail "AWS_DEPLOY_ROLE_ARN" ssm-deploy.sh "$SHA"
ACTIONS_ID_TOKEN_REQUEST_URL="" check "refused: no OIDC token" fail "id-token: write" ssm-deploy.sh "$SHA"
CASE=denied check "send-command denied" fail "not touched" ssm-deploy.sh "$SHA"
CASE=no-server check "no server has the tag" fail "no running server" ssm-deploy.sh "$SHA"
CASE=two-servers check "two servers" fail "more than one server" ssm-deploy.sh "$SHA"
CASE=failed check "deploy.sh fails" fail "ended with status Failed" ssm-deploy.sh "$SHA"
CASE=timed-out check "command timed out" fail "ended with status TimedOut" ssm-deploy.sh "$SHA"
CASE=stuck check "no result in time" fail "no result after 17 minutes" ssm-deploy.sh "$SHA"
CASE=silent check "Success without a live release" fail "did not say which release" ssm-deploy.sh "$SHA"
CASE=wrong-release check "another release is live" fail "but $OTHER is live" ssm-deploy.sh "$SHA"

check "smoke test" pass "smoke-test: passed" smoke-test.sh
CASE=down check "site down" fail "/healthz does not answer" smoke-test.sh
CASE=bad-login check "login refused" fail "HTTP 401" smoke-test.sh
CASE=bad-api check "authenticated call fails" fail "HTTP 500" smoke-test.sh
SMOKE_PASSWORD="" check "smoke secret missing" fail "SMOKE_PASSWORD is empty" smoke-test.sh
APP_HOST="https://x" check "host with https://" fail "host name only" smoke-test.sh

((bad == 0)) || { echo "deploy-workflow-test: FAILED" >&2; exit 1; }
echo "deploy-workflow-test: OK"
