#!/usr/bin/env bash
# Save each runtime image as a tar file for the image scanners (ADR 0015).
# The scanners read these files, so none of them needs the Docker socket, which is root on the host.
# A tar is written again only when the image has changed since it was saved (its image ID is kept
# next to it in <name>.tar.id), so `make scan-images` and `make sbom` share one `docker save`.
# Usage: save-images.sh <dir> <tag> <name>...   saves paynudge-<name>:<tag> as <dir>/<name>.tar
set -euo pipefail

dir="$1"
tag="$2"
shift 2
mkdir -p "$dir"

for name in "$@"; do
  ref="paynudge-${name}:${tag}"
  if ! id="$(docker image inspect --format '{{.Id}}' "$ref" 2>/dev/null)"; then
    echo "save-images: image ${ref} not found; run 'make build' first" >&2
    exit 1
  fi
  tar="${dir}/${name}.tar"
  if [[ -s $tar && -f "${tar}.id" && "$(<"${tar}.id")" == "$id" ]]; then
    echo "save-images: ${ref} unchanged since it was saved, reusing ${tar}"
    continue
  fi
  echo "save-images: docker save ${ref} -> ${tar}"
  rm -f "${tar}.id"
  docker save --output "${tar}.partial" "$ref"
  mv "${tar}.partial" "$tar"
  echo "$id" >"${tar}.id"
done
