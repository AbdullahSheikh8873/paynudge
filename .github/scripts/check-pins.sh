#!/usr/bin/env bash
# Workflow policy check, run by `make check-pins` locally and in CI (P2-AC-04, SEC-04, ADR 0014).
#
# Fails when a workflow in .github/workflows:
#   1. uses an action that is not pinned to a full 40-character commit SHA
#      (a local action `./...` and a `docker://image@sha256:<digest>` are allowed);
#   2. has no top-level `permissions:` key (the token would get the repository default);
#   3. grants `write-all` anywhere.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/../.."
shopt -s nullglob
workflows=(.github/workflows/*.yml .github/workflows/*.yaml)

if ((${#workflows[@]} == 0)); then
  echo "check-pins: no workflows found" >&2
  exit 1
fi

failed=0
pinned='^[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+@[0-9a-f]{40}$'
docker_pinned='^docker://[^@[:space:]]+@sha256:[0-9a-f]{64}$'

for file in "${workflows[@]}"; do
  # Every `uses:` value, with quotes and a trailing comment removed.
  while IFS=: read -r line ref; do
    ref="${ref#"${ref%%[![:space:]]*}"}"   # trim leading spaces
    ref="${ref%%#*}"                        # drop the comment (the tag)
    ref="${ref%"${ref##*[![:space:]]}"}"   # trim trailing spaces
    ref="${ref//\"/}"
    ref="${ref//\'/}"
    if [[ $ref == ./* ]] || [[ $ref =~ $pinned ]] || [[ $ref =~ $docker_pinned ]]; then
      continue
    fi
    echo "$file:$line: not pinned to a full commit SHA: $ref" >&2
    failed=1
  done < <(grep -nE '^[[:space:]]*(-[[:space:]]+)?uses:' "$file" | sed -E 's/^([0-9]+):[[:space:]]*(-[[:space:]]+)?uses:/\1:/')

  if ! grep -qE '^permissions:' "$file"; then
    echo "$file: no top-level 'permissions:' key" >&2
    failed=1
  fi

  if grep -nE 'write-all' "$file" >&2; then
    echo "$file: grants write-all" >&2
    failed=1
  fi
done

if ((failed)); then
  echo "check-pins: FAILED" >&2
  exit 1
fi
echo "check-pins: OK (${#workflows[@]} workflow(s): every action pinned to a commit SHA, top-level permissions set, no write-all)"
