#!/usr/bin/env bash
# Deploy one release, or roll back, from the deploy workflow (spec Phase 5 task 1, ADR 0027).
#
#   1. Checks the argument, the branch and the role ARN before anything signs in.
#   2. Signs in with this job's GitHub OIDC token, as ecr-push.sh does: no key is stored or printed.
#   3. Sends the SSM document paynudge-deploy to the app server, found by its Name tag. The document
#      runs /opt/paynudge/deploy.sh <release> as root and accepts nothing else (ADR 0026).
#   4. Waits for the result. Anything but "exactly one server, Success, and deploy.sh says the release
#      is live" fails the job.
#   5. Prints the server's output. The log is public, so account IDs and IPv4 addresses are hidden, and
#      every line gets a prefix so that GitHub never reads it as a workflow command.
#
# Usage: ssm-deploy.sh <full 40-character SHA | previous>
# Tested with stand-ins by `make deploy-workflow-test`.
set -euo pipefail

readonly REGION=ap-southeast-1
readonly DOCUMENT=paynudge-deploy
readonly TARGET="Key=tag:Name,Values=paynudge-prod-app"
readonly POLL_SECONDS=5
readonly MAX_POLLS=204        # 17 minutes: 1 to reach the server, 15 to run (the document's limit)
readonly MAX_EMPTY_POLLS=12   # 1 minute without any server in the result: nothing has the tag

fail() {
  echo "ssm-deploy: $*" >&2
  exit 1
}

(($# == 1)) || fail "usage: ssm-deploy.sh <full 40-character SHA | previous>"
release="$1"
[[ $release =~ ^([0-9a-f]{40}|previous)$ ]] \
  || fail "the release must be a full 40-character lowercase commit SHA, or the word previous"
[[ ${GITHUB_REF:-} == refs/heads/main ]] || fail "deployments run from main only"

role_pattern='^arn:aws:iam::([0-9]{12}):role/paynudge-github-deploy$'
[[ ${AWS_DEPLOY_ROLE_ARN:-} =~ $role_pattern ]] \
  || fail "AWS_DEPLOY_ROLE_ARN must be the ARN of the role paynudge-github-deploy (secret of the environment prod)"
echo "::add-mask::${BASH_REMATCH[1]}"

[[ -n ${ACTIONS_ID_TOKEN_REQUEST_URL:-} && -n ${ACTIONS_ID_TOKEN_REQUEST_TOKEN:-} ]] \
  || fail "GitHub offers no OIDC token to this job: it needs 'permissions: id-token: write'"

work="$(mktemp -d)"
chmod 700 "$work"
trap 'rm -rf "$work"' EXIT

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
export AWS_ROLE_ARN="$AWS_DEPLOY_ROLE_ARN"
export AWS_WEB_IDENTITY_TOKEN_FILE="$token_file"
export AWS_ROLE_SESSION_NAME="paynudge-deploy-${GITHUB_RUN_ID:-local}"
export AWS_REGION="$REGION"

echo "ssm-deploy: sending ${DOCUMENT} for release ${release}"
# --timeout-seconds: a server that cannot be reached within a minute never runs the command later.
command_id="$(aws ssm send-command --document-name "$DOCUMENT" --targets "$TARGET" \
  --parameters "Release=${release}" --timeout-seconds 60 \
  --comment "GitHub Actions run ${GITHUB_RUN_ID:-local}" \
  --query Command.CommandId --output text)" || fail "the command could not be sent; the server was not touched"

status=Pending
instance=""
empty=0
for ((poll = 1; poll <= MAX_POLLS; poll++)); do
  sleep "$POLL_SECONDS"
  # One failed read is not a failed deployment: try again until the time is up.
  rows="$(aws ssm list-command-invocations --command-id "$command_id" \
    --query 'CommandInvocations[].[InstanceId,Status]' --output text)" || continue
  if [[ -z $rows ]]; then
    ((++empty < MAX_EMPTY_POLLS)) || fail "no running server has the tag Name=paynudge-prod-app"
    continue
  fi
  [[ $rows != *$'\n'* ]] || fail "more than one server has the tag Name=paynudge-prod-app; check all of them"
  read -r instance status <<<"$rows"
  case "$status" in Success | Failed | Cancelled | TimedOut) break ;; esac
done

output=""
if [[ -n $instance ]]; then
  output="$(aws ssm get-command-invocation --command-id "$command_id" --instance-id "$instance" \
    --query '[StandardOutputContent,StandardErrorContent]' --output json | jq -r '.[]')" \
    || echo "ssm-deploy: could not read the server's output" >&2
fi
sed -E -e 's/\b[0-9]{12}\b/***/g' -e 's/\b[0-9]{1,3}([.-][0-9]{1,3}){3}\b/***/g' -e 's/^/server: /' <<<"$output"

case "$status" in
  Success | Failed | Cancelled | TimedOut) ;;
  *) fail "no result after 17 minutes (last status: ${status}); the command may still be running on the server" ;;
esac
if [[ $status != Success ]]; then
  echo "ssm-deploy: if the output says that no rollback is needed, the old release still runs." >&2
  echo "ssm-deploy: otherwise roll back: Actions, deploy, Run workflow, release: previous (docs/runbooks/rollback.md)" >&2
  fail "the deployment of ${release} ended with status ${status}"
fi

live="$(sed -nE 's/^deploy: release ([0-9a-f]{40}) is live: .*/\1/p' <<<"$output" | tail -n 1)"
[[ -n $live ]] || fail "the command succeeded, but deploy.sh did not say which release is live"
[[ $release == previous || $release == "$live" ]] || fail "asked for ${release}, but ${live} is live"

finished="$(date -u +'%Y-%m-%d %H:%M:%S UTC')"
echo "ssm-deploy: release ${live} is live (${finished})"
if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
  {
    echo "### Deployment"
    echo "- Asked for: \`${release}\`"
    echo "- Live: \`${live}\` since ${finished}"
  } >>"$GITHUB_STEP_SUMMARY"
fi
