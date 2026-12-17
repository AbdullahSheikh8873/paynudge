#!/usr/bin/env bash
# Deploy one PayNudge release on this server: sudo /opt/paynudge/deploy.sh <full 40-character git SHA>
# Installed by Ansible (infra/ansible, ADR 0023). Uses only the instance role: no key, no password.
#
#   1. Find the region, the Elastic IP (for the sslip.io name) and the account ID (for the ECR
#      registry) from the instance itself, so no owner value is written in the repository.
#   2. Read the secrets from SSM Parameter Store (/paynudge/prod/*, SecureString).
#   3. Write the new environment to a temporary file (mode 0600, owned by the app user).
#   4. Log in to ECR with a throw-away Docker config, pull every image of the release, log out.
#   5. Only then move the file into place as .env, and let systemd start or update the stack
#      (`up --wait`: the migrations container runs first, the API waits for it).
#   6. Check /healthz through Caddy.
#
# Secrets never reach the terminal, a log or a process argument: no `set -x`, no
# `docker compose config` (it prints every value), and values are written with the printf builtin.
# The output names neither the account ID nor the server's address.
set -euo pipefail
umask 077

readonly APP_DIR=/opt/paynudge
readonly APP_USER=paynudge
readonly PARAM_PATH=/paynudge/prod
readonly IMDS=http://169.254.169.254/latest

log() { printf 'deploy: %s\n' "$*"; }
die() { printf 'deploy: ERROR: %s\n' "$*" >&2; exit 1; }

sha="${1:-}"
[[ $sha =~ ^[0-9a-f]{40}$ ]] || die "usage: sudo $0 <full 40-character git SHA of a release on main>"
((EUID == 0)) || die "run as root: sudo $0 $sha"
[[ -f $APP_DIR/docker-compose.yml ]] || die "$APP_DIR/docker-compose.yml is missing: run the Ansible playbook first"

work="$(mktemp -d)"
new_env=""
# shellcheck disable=SC2329  # called by the EXIT trap below
cleanup() {
  if [[ -n $new_env ]]; then rm -f "$new_env"; fi
  rm -rf "$work"
}
trap cleanup EXIT

# ---- 1. Facts about this instance (IMDSv2) and the account
token="$(curl -fsS --max-time 2 -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 300' "$IMDS/api/token")" \
  || die "cannot reach the instance metadata service"
imds() { curl -fsS --max-time 2 -H "X-aws-ec2-metadata-token: $token" "$IMDS/meta-data/$1"; }
region="$(imds placement/region)" || die "cannot read the region from the instance metadata"
public_ip="$(imds public-ipv4)" || die "the instance has no public IPv4 address (Elastic IP)"
[[ $public_ip =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || die "unexpected public IPv4 address format"
app_host="paynudge-${public_ip//./-}.sslip.io"
account_id="$(aws sts get-caller-identity --region "$region" --query Account --output text)" \
  || die "cannot use the instance role (sts get-caller-identity failed)"
[[ $account_id =~ ^[0-9]{12}$ ]] || die "unexpected account ID format"
registry="$account_id.dkr.ecr.$region.amazonaws.com"
log "region $region, release $sha"

# ---- 2. Secrets from SSM Parameter Store
param() {
  local value
  value="$(aws ssm get-parameter --region "$region" --name "$PARAM_PATH/$1" --with-decryption \
    --query Parameter.Value --output text)" || die "cannot read the SSM parameter $PARAM_PATH/$1"
  [[ -n $value && $value != None && $value != *$'\n'* ]] || die "SSM parameter $PARAM_PATH/$1 is empty or has a line break"
  printf '%s' "$value"
}
postgres_password="$(param POSTGRES_PASSWORD)"
jwt_secret="$(param JWT_SECRET)"
email_from="$(param EMAIL_FROM)"
((${#jwt_secret} >= 32)) || die "JWT_SECRET must be at least 32 characters"
log "read 3 parameters from $PARAM_PATH"

# ---- 3. The new environment, next to .env so that the final move is atomic
new_env="$(mktemp "$APP_DIR/.env.new.XXXXXX")"
{
  printf 'IMAGE_TAG=%s\n' "$sha"
  printf 'AWS_ACCOUNT_ID=%s\n' "$account_id"
  printf 'AWS_REGION=%s\n' "$region"
  printf 'APP_HOST=%s\n' "$app_host"
  printf 'LOG_LEVEL=INFO\n'
  printf 'POSTGRES_PASSWORD=%s\n' "$postgres_password"
  printf 'JWT_SECRET=%s\n' "$jwt_secret"
  printf 'EMAIL_FROM=%s\n' "$email_from"
} >"$new_env"
unset postgres_password jwt_secret
chown "$APP_USER:$APP_USER" "$new_env"
chmod 0600 "$new_env"

# ---- 4. Pull the release from ECR (and the pinned third-party images from Docker Hub)
export DOCKER_CONFIG="$work/docker"
aws ecr get-login-password --region "$region" \
  | docker login --username AWS --password-stdin "$registry" >/dev/null 2>&1 \
  || die "docker login to ECR failed"
compose() { docker compose --project-directory "$APP_DIR" "$@"; }
compose --env-file "$new_env" pull --quiet || die "pulling the images of release $sha failed (is it in ECR?)"
docker logout "$registry" >/dev/null 2>&1 || true
log "pulled the images of release $sha"

# ---- 5. Switch to the new environment and start or update the stack
mv -f "$new_env" "$APP_DIR/.env"
log "wrote $APP_DIR/.env (mode 0600, owner $APP_USER)"
systemctl reload-or-restart paynudge.service \
  || die "the stack did not become healthy: systemctl status paynudge; docker compose --project-directory $APP_DIR ps"
log "stack is up and every container is healthy"

# ---- 6. /healthz through Caddy, on this machine. --insecure: this checks the routing only; the
# certificate is checked from outside (P4-AC-02, and the Phase 5 smoke test). On the first start
# Caddy may still be getting its certificate, so wait up to 2 minutes.
for _ in $(seq 1 40); do
  if [[ "$(curl -fsS --insecure --max-time 5 --resolve "$app_host:443:127.0.0.1" \
    "https://$app_host/healthz" 2>/dev/null)" == '{"status":"ok"}' ]]; then
    log "release $sha is live: /healthz answers through Caddy"
    exit 0
  fi
  sleep 3
done
die "the stack runs, but /healthz does not answer through Caddy: docker compose --project-directory $APP_DIR logs caddy"
