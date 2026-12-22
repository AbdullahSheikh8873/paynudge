#!/usr/bin/env bash
# `make deploy-test`: run deploy.sh through deployments, failures and rollbacks, with stand-ins for
# everything it calls. Local only: no AWS, no Docker, no server; a few seconds.
#
# What it proves: which release is chosen and recorded (ADR 0025), that a failure is never recorded,
# the lock, the argument check, and that no secret or account ID is in the script's own output.
# What it cannot prove: real images, systemd and the instance role (docs/runbooks/rollback.md, the
# owner's test on the server).
#
# How: a copy of deploy.sh with three changes (APP_DIR and LOCK_FILE point to a temporary directory,
# the root check is removed) and PATH stand-ins. BAD_START / BAD_HEALTH / BAD_PULL name a release
# whose containers do not become healthy / whose /healthz does not answer / that is not in ECR.
set -euo pipefail

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
t="$(mktemp -d)"
trap 'rm -rf "$t"' EXIT
mkdir -p "$t/bin" "$t/app" "$t/tmp"
touch "$t/app/docker-compose.yml"
export APP="$t/app"

sed -e "s|^readonly APP_DIR=.*|readonly APP_DIR=$t/app|" \
  -e "s|^readonly LOCK_FILE=.*|readonly LOCK_FILE=$t/lock|" \
  -e '/^((EUID == 0))/d' \
  "$repo/infra/ansible/roles/paynudge/files/deploy.sh" >"$t/deploy.sh"
if ! grep -q "APP_DIR=$t/app" "$t/deploy.sh" || ! grep -q "LOCK_FILE=$t/lock" "$t/deploy.sh" \
  || grep -q EUID "$t/deploy.sh"; then
  echo "deploy-test: could not adapt the copy" >&2
  exit 1
fi

cat >"$t/bin/curl" <<'EOF'
#!/usr/bin/env bash
case "$*" in
  *api/token*) printf 'test-token' ;;
  *placement/region*) printf 'ap-southeast-1' ;;
  *public-ipv4*) printf '192.0.2.10' ;;
  */healthz*)
    [[ -n ${BAD_HEALTH:-} ]] && grep -q "^IMAGE_TAG=$BAD_HEALTH$" "$APP/.env" && exit 22
    printf '{"status":"ok"}' ;;
  *) echo "curl stand-in: unexpected call: $*" >&2; exit 1 ;;
esac
EOF
cat >"$t/bin/aws" <<'EOF'
#!/usr/bin/env bash
case "$1 $2" in
  "sts get-caller-identity") echo 000000000000 ;;
  "ssm get-parameter") echo test-secret-value-0123456789abcdef0123456789 ;;
  "ecr get-login-password") echo test-secret-login ;;
  *) echo "aws stand-in: unexpected call: $*" >&2; exit 1 ;;
esac
EOF
cat >"$t/bin/docker" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  login) cat >/dev/null ;;
  logout) ;;
  compose)
    env_file="$(sed -n 's/.*--env-file \([^ ]*\) pull .*/\1/p' <<<"$*")"
    [[ -n $env_file ]] || { echo "docker stand-in: unexpected call: $*" >&2; exit 1; }
    [[ -n ${BAD_PULL:-} ]] && grep -q "^IMAGE_TAG=$BAD_PULL$" "$env_file" && exit 1
    exit 0 ;;
  *) echo "docker stand-in: unexpected call: $*" >&2; exit 1 ;;
esac
EOF
cat >"$t/bin/systemctl" <<'EOF'
#!/usr/bin/env bash
case "$1" in
  is-active) [[ -z ${INACTIVE:-} ]] ;;
  reload-or-restart)
    [[ -n ${BAD_START:-} ]] && grep -q "^IMAGE_TAG=$BAD_START$" "$APP/.env" && exit 1
    exit 0 ;;
  *) echo "systemctl stand-in: unexpected call: $*" >&2; exit 1 ;;
esac
EOF
# The app user does not exist here, and the /healthz loop must not take two minutes.
printf '#!/usr/bin/env bash\nexit 0\n' | tee "$t/bin/chown" >"$t/bin/sleep"
chmod +x "$t/bin/"*

sha() { printf "%040d" 0 | tr 0 "$1"; }
A="$(sha a)"; B="$(sha b)"; C="$(sha c)"; D="$(sha d)"

failures=0
# expect DESCRIPTION EXIT .env-RELEASE CURRENT PREVIOUS ARGS...: runs deploy.sh with ARGS and
# compares its exit code and the three releases afterwards ("-" means: no such file).
value() { if [[ -f $1 ]]; then sed 's/^IMAGE_TAG=//;t;/=/d' "$1"; else echo -; fi; }
short() { local v; for v in "$@"; do printf '%s ' "${v:0:1}"; done; }
expect() {
  local what=$1 code=$2 want got rc=0
  want="$(short "$3" "$4" "$5")"
  shift 5
  PATH="$t/bin:$PATH" TMPDIR="$t/tmp" bash "$t/deploy.sh" "$@" >"$t/out.txt" 2>&1 || rc=$?
  cat "$t/out.txt" >>"$t/all.txt"
  got="$(short "$(value "$APP/.env")" "$(value "$APP/release.current")" "$(value "$APP/release.previous")")"
  if [[ $((rc != 0)) == "$code" && $got == "$want" ]]; then
    printf 'PASS  %s: exit %s, .env/current/previous = %s\n' "$what" "$rc" "$got"
  else
    printf 'FAIL  %s: exit %s (want %s), got %s, want %s\n' "$what" "$rc" "$code" "$got" "$want"
    sed 's/^/      /' "$t/out.txt"
    failures=$((failures + 1))
  fi
}
says() {
  if grep -q -- "$1" "$t/out.txt"; then printf 'PASS    says "%s"\n' "$1"
  else printf 'FAIL    does not say "%s"\n' "$1"; failures=$((failures + 1)); fi
}
reset() { rm -f "$APP/.env" "$APP"/release.*; }

echo "== 1. arguments"
expect "no argument" 1 - - -
expect "a short SHA" 1 - - - abc1234
expect "latest" 1 - - - latest
expect "a SHA and something else" 1 - - - "$A" "$B"
expect "previous on a new server" 1 - - - previous
says "no previous release is recorded"

echo "== 2. healthy deployments"
expect "first deployment, A" 0 "$A" "$A" - "$A"
expect "A again changes no record" 0 "$A" "$A" - "$A"
expect "B" 0 "$B" "$B" "$A" "$B"

echo "== 3. B is healthy but bad: roll back once, not twice"
expect "previous goes to A" 0 "$A" "$A" - previous
expect "previous again is refused" 1 "$A" "$A" - previous
says "give an explicit SHA"
expect "C after the rollback" 0 "$C" "$C" "$A" "$C"

echo "== 4. D does not start: it is not recorded, and previous goes to C, not to A"
BAD_START="$D" expect "D fails" 1 "$D" "$C" "$A" "$D"
expect "previous goes to C" 0 "$C" "$C" "$A" previous
says "did not succeed"
BAD_HEALTH="$D" expect "D starts, /healthz fails" 1 "$D" "$C" "$A" "$D"
expect "a fixed release B straight after the failure" 0 "$B" "$B" "$C" "$B"

echo "== 5. a release that is not in ECR changes nothing"
BAD_PULL="$D" expect "D cannot be pulled" 1 "$B" "$B" "$C" "$D"
says "the running release was not touched"

echo "== 6. a server that already runs A, from before the records existed"
reset; printf 'IMAGE_TAG=%s\n' "$A" >"$APP/.env"
BAD_START="$B" expect "B fails; A was recorded first" 1 "$B" "$A" - "$B"
expect "previous goes to A" 0 "$A" "$A" - previous
reset; printf 'IMAGE_TAG=%s\n' "$A" >"$APP/.env"
INACTIVE=1 expect "a stopped stack is not recorded as healthy" 0 "$B" "$B" - "$B"

echo "== 7. a damaged record, and the lock"
echo garbage >"$APP/release.previous"
expect "a damaged record is refused" 1 "$B" "$B" g previous
rm "$APP/release.previous"
exec 8>"$t/lock"; flock 8
expect "a second deployment at the same time" 1 "$B" "$B" - "$C"
says "another deployment is running"
exec 8>&-

echo "== 8. the output and what is left behind"
if grep -Eq 'test-secret|test-token|000000000000|192\.0\.2\.10|192-0-2-10' "$t/all.txt"; then
  echo "FAIL  a secret, the account ID or the address is in the output"; failures=$((failures + 1))
else echo "PASS  no secret, account ID or address in the output of any run"; fi
if [[ -z "$(ls -A "$t/tmp")" && "$(find "$APP" -mindepth 1 | wc -l)" == 3 ]]; then
  echo "PASS  no temporary file left"
else echo "FAIL  files left behind:"; find "$APP" "$t/tmp" -mindepth 1; failures=$((failures + 1)); fi

echo
if ((failures > 0)); then echo "deploy-test: $failures check(s) FAILED" >&2; exit 1; fi
echo "deploy-test: all checks passed"
