#!/usr/bin/env bash
# Read-only, anonymous: list the tags of the three public GHCR packages through the OCI
# distribution API. An anonymous pull token is requested per repository (no login, no credential);
# it is never printed. Phase 2 PR 4 evidence (P2-AC-05), run from WSL:
#   bash docs/evidence/p2/pr4-ghcr-tags.sh > docs/evidence/p2/pr4-ghcr-tags.txt
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
owner=abdullahsheikh8873
echo "# GHCR tag lists, read anonymously on $(date -u +%Y-%m-%dT%H:%M:%SZ) (no docker login, no gh token)"
echo "# GET https://ghcr.io/v2/$owner/paynudge-<name>/tags/list with an anonymous pull token"
for n in api worker web; do
  repo="$owner/paynudge-$n"
  token=$(curl -fsS "https://ghcr.io/token?scope=repository:$repo:pull" | jq -r .token)
  echo
  echo "paynudge-$n:"
  curl -fsS -H "Authorization: Bearer $token" "https://ghcr.io/v2/$repo/tags/list" | jq -c '{name, tags}'
done
echo
echo "# origin/main (the release run's commit):"
git rev-parse origin/main
