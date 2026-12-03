#!/usr/bin/env bash
# Create or top up deploy/local/.env from deploy/local/.env.example.
#
# - A key that is missing from .env is added. If its example value is CHANGE_ME, it gets a fresh
#   random value from `openssl rand`; otherwise the example value is copied.
# - Existing values are never changed, so running this again is safe.
# - The file is created with mode 600 and is ignored by Git. Its values only work on this machine.
set -euo pipefail

dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
example="$dir/.env.example"
env_file="$dir/.env"

umask 077
touch "$env_file"
chmod 600 "$env_file"

added=0
while IFS= read -r line || [[ -n $line ]]; do
  [[ $line =~ ^([A-Z][A-Z0-9_]*)=(.*)$ ]] || continue
  key="${BASH_REMATCH[1]}"
  value="${BASH_REMATCH[2]}"
  grep -q "^${key}=" "$env_file" && continue
  if [[ $value == CHANGE_ME ]]; then
    value="$(openssl rand -hex 32)"
  fi
  printf '%s=%s\n' "$key" "$value" >>"$env_file"
  added=$((added + 1))
done <"$example"

if ((added > 0)); then
  echo "init-env: added $added variable(s) to deploy/local/.env"
fi
