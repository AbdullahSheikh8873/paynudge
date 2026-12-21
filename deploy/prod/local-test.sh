#!/usr/bin/env bash
# Run the production stack (deploy/prod) on this machine and check it, with Caddy's local CA and
# Mailpit instead of Let's Encrypt and SES (compose.local-test.yml). No AWS access.
#
#   deploy/prod/local-test.sh up      create .env.local-test if missing, start, wait until healthy
#   deploy/prod/local-test.sh check   routing, headers, TLS, published ports, networks, e2e flow
#   deploy/prod/local-test.sh down    stop and delete the test containers and volumes
#
# The images are the local ones from `make build` (IMAGE_TAG, default `local`). The project name
# is paynudge-prodtest, so the development stack's volumes are never touched; but both stacks use
# the subnet 10.89.0.0/24 (ADR 0013), so the development stack must be stopped first (`make down`).
set -euo pipefail

dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
env_file="$dir/.env.local-test"
project=paynudge-prodtest
http_port="${PRODTEST_HTTP_PORT:-8081}"
https_port="${PRODTEST_HTTPS_PORT:-8443}"

compose() {
  docker compose --project-name "$project" --env-file "$env_file" \
    --file "$dir/docker-compose.yml" --file "$dir/compose.local-test.yml" "$@"
}

# Test-only values, ignored by Git (.env.*). The secrets are random and work only here; they are
# kept between runs because PostgreSQL stores its password in the volume on the first start.
write_env() {
  [[ -f $env_file ]] && return
  umask 077
  cat >"$env_file" <<EOF
IMAGE_TAG=local
AWS_ACCOUNT_ID=not-used-locally
AWS_REGION=ap-southeast-1
APP_HOST=paynudge.localhost
LOG_LEVEL=INFO
POSTGRES_PASSWORD=$(openssl rand -hex 32)
JWT_SECRET=$(openssl rand -hex 32)
EMAIL_FROM=PayNudge <no-reply@paynudge.localhost>
EOF
  echo "local-test: created deploy/prod/.env.local-test (test values only)"
}

host() { sed -n 's/^APP_HOST=//p' "$env_file"; }

cmd_up() {
  if docker network inspect paynudge_default >/dev/null 2>&1; then
    echo "local-test: the development stack's network exists (same subnet, ADR 0013); run 'make down' first" >&2
    exit 1
  fi
  write_env
  compose up --detach --wait
  echo "local-test: up. https://$(host):$https_port (certificate from Caddy's local CA)," \
    "Mailpit http://localhost:${PRODTEST_MAILPIT_PORT:-8025}"
}

failures=0
pass() { printf 'PASS  %s\n' "$1"; }
fail() { printf 'FAIL  %s\n' "$1"; failures=$((failures + 1)); }
# check DESCRIPTION COMMAND [ARGS...]: PASS if the command succeeds. No eval.
check() { local what=$1; shift; if "$@"; then pass "$what"; else fail "$what"; fi; }
not() { ! "$@"; }
quiet() { "$@" >/dev/null 2>&1; }

cmd_check() {
  [[ -f $env_file ]] || { echo "local-test: run 'up' first" >&2; exit 1; }
  local h tmp
  h="$(host)"
  tmp="$(mktemp -d)"
  trap 'rm -rf "$tmp"' RETURN

  echo "== Published ports"
  # The production file alone, with the placeholder values: only caddy may publish a port.
  local published
  published="$(docker compose --project-name "$project" --env-file "$dir/.env.example" \
    --file "$dir/docker-compose.yml" config --format json \
    | jq -r '.services | to_entries[] | select(.value.ports) | "\(.key) \([.value.ports[].target] | sort | join(","))"')"
  check "docker-compose.yml: only caddy publishes ports (80,443): got '$published'" \
    [ "$published" = "caddy 80,443" ]
  local running
  running="$(docker ps --filter "label=com.docker.compose.project=$project" --format '{{.Names}} {{.Ports}}' \
    | awk '/->/ {print $1}' | sort | tr '\n' ' ')"
  check "running: published ports only on caddy and the test-only mailpit: got '$running'" \
    [ "$running" = "${project}-caddy-1 ${project}-mailpit-1 " ]

  echo "== HTTPS through Caddy (certificate checked against Caddy's local root CA)"
  compose exec -T caddy cat /data/caddy/pki/authorities/local/root.crt >"$tmp/root.crt"
  https() {
    curl --silent --show-error --max-time 10 --cacert "$tmp/root.crt" \
      --resolve "$h:$https_port:127.0.0.1" "$@"
  }
  code() { https --output /dev/null --write-out '%{http_code}' "$1" || true; }
  local base="https://$h:$https_port"
  https --dump-header "$tmp/healthz.h" --output "$tmp/healthz.b" "$base/healthz" || true
  check "/healthz is 200" grep -q '^HTTP/[0-9.]* 200' "$tmp/healthz.h"
  check "/healthz body is {\"status\":\"ok\"}" [ "$(cat "$tmp/healthz.b")" = '{"status":"ok"}' ]
  check "/healthz is answered by the API (X-Request-ID header, set only by the API)" \
    grep -qi '^x-request-id:' "$tmp/healthz.h"
  check "/api/v1/clients without a token is the API's 401 (prefix /api stripped)" \
    [ "$(code "$base/api/v1/clients")" = 401 ]
  https --dump-header "$tmp/root.h" --output /dev/null "$base/" || true
  check "/ is served by web (200 or a redirect to /login), not by the API" \
    grep -Eq '^HTTP/[0-9.]* (200|307|308)' "$tmp/root.h"
  check "/ has no X-Request-ID (it did not reach the API)" not grep -qi '^x-request-id:' "$tmp/root.h"
  local path
  for path in /metrics /metrics/x /api/metrics; do
    check "$path is 404" [ "$(code "$base$path")" = 404 ]
  done
  check "HSTS header" grep -qi '^strict-transport-security: max-age=31536000' "$tmp/root.h"
  check "X-Content-Type-Options: nosniff" grep -qi '^x-content-type-options: nosniff' "$tmp/root.h"
  check "Referrer-Policy header" grep -qi '^referrer-policy: strict-origin-when-cross-origin' "$tmp/root.h"
  check "no Server or X-Powered-By header" \
    not grep -Eqi '^(server|x-powered-by):' "$tmp/root.h" "$tmp/healthz.h"
  check "no HTTP/3 advertised (no Alt-Svc)" not grep -qi '^alt-svc:' "$tmp/root.h"
  local redirect
  redirect="$(curl --silent --max-time 10 --output /dev/null --write-out '%{http_code} %{redirect_url}' \
    --header "Host: $h" "http://127.0.0.1:$http_port/invoices" || true)"
  check "HTTP redirects to HTTPS: got '$redirect'" [ "$redirect" = "308 https://$h/invoices" ]

  echo "== Caddy is not root (ADR 0024)"
  check "caddy runs as UID 10002" [ "$(compose exec -T caddy id -u)" = 10002 ]
  check "caddy has no effective capability (binding 80/443 needs none)" \
    [ "$(compose exec -T caddy awk '/^CapEff:/ {print $2}' /proc/1/status)" = 0000000000000000 ]
  check "caddy-volumes finished and gave the volumes to UID 10002" \
    [ "$(compose exec -T caddy stat -c %u /data/caddy)" = 10002 ]

  echo "== Networks"
  check "caddy cannot resolve postgres (not on the backend network)" \
    not quiet compose exec -T caddy nslookup postgres
  check "web has no route out (internal network)" quiet compose exec -T web node -e \
    'fetch("https://sts.amazonaws.com", {signal: AbortSignal.timeout(5000)}).then(() => process.exit(1), () => process.exit(0))'
  check "postgres has no route out (internal network)" \
    not quiet compose exec -T postgres wget -q -T 5 -O /dev/null https://sts.amazonaws.com
  if compose exec -T worker python -c "import urllib.request as u; u.urlopen('https://email.ap-southeast-1.amazonaws.com', timeout=5)" 2>"$tmp/egress.err" \
    || grep -q "HTTPError" "$tmp/egress.err"; then
    pass "worker reaches the SES endpoint (egress network)"
  else
    printf 'WARN  worker could not reach the SES endpoint: no internet here, or egress is broken\n'
  fi

  echo "== End-to-end flow through Caddy, email to Mailpit"
  if compose --profile test run --rm e2e; then pass "e2e smoke check"; else fail "e2e smoke check"; fi

  echo
  if ((failures > 0)); then
    echo "local-test: $failures check(s) FAILED" >&2
    exit 1
  fi
  echo "local-test: all checks passed"
}

cmd_down() {
  [[ -f $env_file ]] || write_env
  compose --profile test down --volumes --remove-orphans
}

case "${1:-}" in
  up) cmd_up ;;
  check) cmd_check ;;
  down) cmd_down ;;
  *) echo "usage: $0 up|check|down" >&2; exit 2 ;;
esac
