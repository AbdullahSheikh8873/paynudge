#!/usr/bin/env bash
# Push one scanned image to Amazon ECR from the release workflow, with no stored AWS key
# (spec Phase 3 task 6, P3-AC-01, P3-AC-06, ADR 0021).
#
#   1. Reads the role ARN from AWS_ROLE_ARN (a repository secret, so GitHub hides it in the log),
#      takes the account ID from it and hides that too: the registry host contains it.
#   2. Checks the tag with push-image.sh --dry-run before anything logs in.
#   3. Asks GitHub for this job's OIDC token (audience sts.amazonaws.com). GitHub offers it only to a
#      job with `permissions: id-token: write`.
#   4. Lets the AWS CLI exchange the token for the role's credentials (AssumeRoleWithWebIdentity,
#      through AWS_ROLE_ARN and AWS_WEB_IDENTITY_TOKEN_FILE). The keys never appear in a variable,
#      a file or the log, and expire after an hour.
#   5. Logs Docker in to ECR with a configuration directory of its own, runs push-image.sh, then
#      logs out and deletes the token, the configuration and the credentials, also on failure.
#
# Usage: ecr-push.sh <dir> <name> <sha>
# The region is fixed, as everywhere in the project (ADR 0018). The AWS CLI v2, curl and jq come
# with GitHub's ubuntu-24.04 runner image.
set -euo pipefail

if (($# != 3)); then
  echo "usage: ecr-push.sh <dir> <name> <sha>" >&2
  exit 2
fi
dir="$1"
name="$2"
sha="$3"
region="ap-southeast-1"
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

fail() {
  echo "ecr-push: $*" >&2
  exit 1
}

role_pattern='^arn:aws:iam::([0-9]{12}):role/paynudge-github-actions$'
[[ ${AWS_ROLE_ARN:-} =~ $role_pattern ]] \
  || fail "AWS_ROLE_ARN must be the ARN of the role paynudge-github-actions (repository secret AWS_ROLE_ARN)"
account_id="${BASH_REMATCH[1]}"
# From here on GitHub prints *** instead of the account ID in this step's log.
echo "::add-mask::${account_id}"
registry="${account_id}.dkr.ecr.${region}.amazonaws.com"

bash "${here}/push-image.sh" --dry-run "$dir" "$name" "$sha" "$registry"

[[ -n ${ACTIONS_ID_TOKEN_REQUEST_URL:-} && -n ${ACTIONS_ID_TOKEN_REQUEST_TOKEN:-} ]] \
  || fail "GitHub offers no OIDC token to this job: it needs 'permissions: id-token: write'"

work="$(mktemp -d)"
chmod 700 "$work"
cleanup() {
  docker logout "$registry" >/dev/null 2>&1 || true
  rm -rf "$work"
}
trap cleanup EXIT

token_file="${work}/oidc-token"
(
  umask 077
  curl --fail --silent --show-error --retry 3 \
    --header "Authorization: Bearer ${ACTIONS_ID_TOKEN_REQUEST_TOKEN}" \
    "${ACTIONS_ID_TOKEN_REQUEST_URL}&audience=sts.amazonaws.com" \
    | jq -r '.value // empty' >"$token_file"
)
[[ -s $token_file ]] || fail "GitHub returned no OIDC token"
echo "::add-mask::$(<"$token_file")"

# Only the web identity: no key or profile from the environment may take precedence.
unset AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY AWS_SESSION_TOKEN AWS_PROFILE
export AWS_ROLE_ARN
export AWS_WEB_IDENTITY_TOKEN_FILE="$token_file"
export AWS_ROLE_SESSION_NAME="paynudge-release-${GITHUB_RUN_ID:-local}-${name}"
export AWS_REGION="$region"
export DOCKER_CONFIG="${work}/docker"

identity="$(aws sts get-caller-identity --query Arn --output text)"
echo "ecr-push: signed in as ${identity#*:assumed-role/}"

aws ecr get-login-password | docker login --username AWS --password-stdin "$registry"
bash "${here}/push-image.sh" "$dir" "$name" "$sha" "$registry"
