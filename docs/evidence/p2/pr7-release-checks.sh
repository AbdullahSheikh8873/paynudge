#!/usr/bin/env bash
# Read-only checks over every release run so far (P2-AC-03 and P2-AC-05 say "every release run").
# 1. gh: the release runs of release.yml and the artifacts of each run (three SBOM artifacts?).
# 2. GHCR, anonymous (as pr4-ghcr-tags.sh): the tag list of each package (only full SHAs, no latest?).
# Run from the repository root in WSL with an authenticated `gh`:
#   bash docs/evidence/p2/pr7-release-checks.sh > docs/evidence/p2/pr7-release-checks.txt
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
owner=abdullahsheikh8873
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

echo "# Release runs, SBOM artifacts and GHCR tags, read on $(date -u +%Y-%m-%dT%H:%M:%SZ)"
echo
echo "## 1. gh run list --workflow release.yml --json databaseId,number,event,headBranch,headSha,conclusion,startedAt,updatedAt"
gh run list --workflow release.yml --limit 100 \
  --json databaseId,number,event,headBranch,headSha,conclusion,startedAt,updatedAt > "$tmp/release.json"
jq . "$tmp/release.json"
echo

echo "## 2. Artifacts per release run: gh api repos/{owner}/{repo}/actions/runs/<id>/artifacts"
fail=0
for id in $(jq -r '.[].databaseId' "$tmp/release.json"); do
  n=$(jq -r --argjson id "$id" '.[] | select(.databaseId == $id) | .number' "$tmp/release.json")
  echo
  echo "release run #$n ($id): name, size in bytes, expired"
  gh api "repos/{owner}/{repo}/actions/runs/$id/artifacts" \
    --jq '.artifacts[] | [.name, .size_in_bytes, .expired] | @tsv' | sort | tee "$tmp/a.tsv"
  sboms=$(cut -f1 "$tmp/a.tsv" | grep -cE '^sbom-paynudge-(api|worker|web)$' || true)
  echo "-> SBOM artifacts: $sboms of 3"
  [ "$sboms" -eq 3 ] || fail=1
done
echo
echo "P2-AC-03 (three SBOM artifacts in every release run): $([ $fail -eq 0 ] && echo PASS || echo FAIL)"
echo

echo "## 3. GHCR tag lists, anonymous (no docker login, no gh token)"
echo "# GET https://ghcr.io/v2/$owner/paynudge-<name>/tags/list with an anonymous pull token"
jq -r '.[] | select(.conclusion == "success") | .headSha' "$tmp/release.json" | sort > "$tmp/shas.txt"
fail=0
for n in api worker web; do
  repo="$owner/paynudge-$n"
  token=$(curl -fsS "https://ghcr.io/token?scope=repository:$repo:pull" | jq -r .token)
  echo
  echo "paynudge-$n:"
  curl -fsS -H "Authorization: Bearer $token" "https://ghcr.io/v2/$repo/tags/list" > "$tmp/tags.json"
  jq -c '{name, tags}' "$tmp/tags.json"
  jq -r '.tags[]' "$tmp/tags.json" | sort > "$tmp/t.txt"
  if grep -qx latest "$tmp/t.txt"; then echo "-> a latest tag exists"; fail=1; fi
  if grep -vqE '^[0-9a-f]{40}$' "$tmp/t.txt"; then echo "-> a tag that is not a full SHA"; fail=1; fi
  if diff -q "$tmp/t.txt" "$tmp/shas.txt" >/dev/null; then
    echo "-> tags = the commits of the successful release runs"
  else
    echo "-> tags differ from the commits of the successful release runs"; fail=1
  fi
done
echo
echo "P2-AC-05 (only full-SHA tags, no latest, one per successful release run): $([ $fail -eq 0 ] && echo PASS || echo FAIL)"
