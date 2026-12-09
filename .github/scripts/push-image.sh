#!/usr/bin/env bash
# Publish one scanned runtime image (release workflow, ADR 0016).
#
# The scan job saved the image with `make image-tars` as <dir>/<name>.tar, with its image ID in
# <dir>/<name>.tar.id, and uploaded both only after the Trivy gate passed. This script:
#   1. checks the tag: only a full 40-character git commit SHA is accepted (P2-AC-05: no `latest`,
#      no other mutable tag);
#   2. loads the tar and checks the loaded image has the image ID that was scanned;
#   3. tags it <registry>/<owner>/paynudge-<name>:<sha> (owner in lower case, as the registry needs);
#   4. pushes that one tag;
#   5. checks the registry now holds the same image: its image configuration digest (which fixes
#      every layer) equals the one in the scanned tar.
#
# Usage: push-image.sh [--dry-run] <dir> <name> <sha> <owner>
#   --dry-run  check the arguments and print the image reference only (no Docker needed)
# RELEASE_REGISTRY (default ghcr.io) and RELEASE_REGISTRY_INSECURE=1 (plain HTTP) exist only to
# test against a throw-away registry on 127.0.0.1; the workflow sets neither.
set -euo pipefail

dry_run=0
if [[ ${1:-} == --dry-run ]]; then
  dry_run=1
  shift
fi
if (($# != 4)); then
  echo "usage: push-image.sh [--dry-run] <dir> <name> <sha> <owner>" >&2
  exit 2
fi
dir="$1"
name="$2"
sha="$3"
owner="${4,,}"
registry="${RELEASE_REGISTRY:-ghcr.io}"
inspect_flags=(--verbose)
if [[ ${RELEASE_REGISTRY_INSECURE:-0} == 1 ]]; then
  inspect_flags+=(--insecure)
fi

fail() {
  echo "push-image: $*" >&2
  exit 1
}

[[ $name =~ ^(api|worker|web)$ ]] || fail "unknown image '${name}' (expected api, worker or web)"
[[ $sha =~ ^[0-9a-f]{40}$ ]] \
  || fail "refusing tag '${sha}': release images are tagged only with the full 40-character commit SHA"
[[ $owner =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?$ ]] || fail "invalid owner '${owner}'"

local_ref="paynudge-${name}:${sha}"
ref="${registry}/${owner}/paynudge-${name}:${sha}"

if ((dry_run)); then
  echo "push-image: would push ${local_ref} as ${ref}"
  exit 0
fi

tar="${dir}/${name}.tar"
[[ -s $tar && -s "${tar}.id" ]] || fail "${tar} or ${tar}.id is missing (the scan job uploads them only after the gate passed)"
scanned_id="$(<"${tar}.id")"

# The image configuration digest recorded in the tar that Trivy and Syft read.
scanned_config="$(tar --extract --to-stdout --file "$tar" manifest.json | jq -r '.[0].Config')"
scanned_config="sha256:${scanned_config##*/}"
scanned_config="${scanned_config%.json}"
[[ $scanned_config =~ ^sha256:[0-9a-f]{64}$ ]] || fail "cannot read the image configuration digest from ${tar}"

echo "push-image: docker load ${tar}"
docker load --input "$tar"
loaded_id="$(docker image inspect --format '{{.Id}}' "$local_ref")"
[[ $loaded_id == "$scanned_id" ]] \
  || fail "loaded ${local_ref} has ID ${loaded_id}, but the scanned image had ${scanned_id}"
echo "push-image: ${local_ref} is the scanned image (${scanned_id})"

docker tag "$local_ref" "$ref"
docker push "$ref"

# Read the manifest back from the registry. With Docker's containerd image store the tag can point
# to an index (the image plus a build attestation); pick the linux/amd64 image from it.
remote_config="$(docker manifest inspect "${inspect_flags[@]}" "$ref" | jq -r '
  [if type == "array" then .[] else . end
   | select((.Descriptor.platform.architecture // "amd64") == "amd64"
            and (.Descriptor.platform.os // "linux") == "linux")
   | (.SchemaV2Manifest // .OCIManifest).config.digest]
  | first // empty')"
[[ $remote_config == "$scanned_config" ]] \
  || fail "the registry has configuration ${remote_config:-<none>} for ${ref}, expected ${scanned_config}"

pushed="$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$ref" \
  | grep -F "${registry}/${owner}/paynudge-${name}@" | head -n 1 || true)"
echo "push-image: pushed ${ref} (${pushed:-digest not reported}); configuration ${remote_config} matches the scanned tar"

if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
  {
    echo "### Published paynudge-${name}"
    echo
    echo "| | |"
    echo "|---|---|"
    echo "| Tag | \`${ref}\` |"
    echo "| Digest | \`${pushed#*@}\` |"
    echo "| Image ID (as scanned) | \`${scanned_id}\` |"
    echo "| Configuration digest (scanned tar = registry) | \`${remote_config}\` |"
  } >>"$GITHUB_STEP_SUMMARY"
fi
