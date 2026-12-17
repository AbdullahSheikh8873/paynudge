#!/usr/bin/env bash
# Publish one scanned runtime image (release workflow, ADR 0016, ADR 0021).
#
# The scan job saved the image with `make image-tars` as <dir>/<name>.tar, with its image ID in
# <dir>/<name>.tar.id, and uploaded both only after the Trivy gate passed. This script:
#   1. checks the tag: only a full 40-character git commit SHA is accepted (P2-AC-05: no `latest`,
#      no other mutable tag);
#   2. loads the tar and checks the loaded image has the image ID that was scanned;
#   3. tags it <registry>/paynudge/<name>:<sha> and pushes that one tag, unless the registry
#      already holds exactly this image under that tag (a re-run of the job: ECR tags are
#      immutable, so a second push would be refused);
#   4. checks the registry now holds the same image: its image configuration digest (which fixes
#      every layer) equals the one in the scanned tar.
#
# Usage: push-image.sh [--dry-run] <dir> <name> <sha> <registry>
#   <registry>  the registry host, for example the account's ECR registry (ecr-push.sh passes it)
#   --dry-run   check the arguments and print the image reference only (no Docker needed)
# RELEASE_REGISTRY_INSECURE=1 (plain HTTP) exists only to test against a throw-away registry on
# 127.0.0.1; the workflow never sets it.
#
# In the workflow the registry host contains the account ID; ecr-push.sh masks it in the log
# before calling this script. The job summary therefore names the repository without the host.
set -euo pipefail

dry_run=0
if [[ ${1:-} == --dry-run ]]; then
  dry_run=1
  shift
fi
if (($# != 4)); then
  echo "usage: push-image.sh [--dry-run] <dir> <name> <sha> <registry>" >&2
  exit 2
fi
dir="$1"
name="$2"
sha="$3"
registry="$4"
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
[[ $registry =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?(:[0-9]{1,5})?$ ]] || fail "invalid registry host '${registry}'"

local_ref="paynudge-${name}:${sha}"
repository="paynudge/${name}"
ref="${registry}/${repository}:${sha}"
# What this script prints: the repository and tag without the registry host, so the account ID
# never depends on masking in our own lines (Docker's own output still names the host).
shown="${repository}:${sha}"

if ((dry_run)); then
  echo "push-image: would push ${local_ref} as ${shown}"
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

# The configuration digest of the linux/amd64 image behind a tag in the registry, or nothing. With
# Docker's containerd image store the tag can point to an index (the image plus a build
# attestation); the attestation has the platform unknown/unknown and is skipped.
remote_config() {
  docker manifest inspect "${inspect_flags[@]}" "$1" 2>/dev/null | jq -r '
    [if type == "array" then .[] else . end
     | select((.Descriptor.platform.architecture // "amd64") == "amd64"
              and (.Descriptor.platform.os // "linux") == "linux")
     | (.SchemaV2Manifest // .OCIManifest).config.digest]
    | first // empty'
}

echo "push-image: docker load ${tar}"
docker load --input "$tar"
loaded_id="$(docker image inspect --format '{{.Id}}' "$local_ref")"
[[ $loaded_id == "$scanned_id" ]] \
  || fail "loaded ${local_ref} has ID ${loaded_id}, but the scanned image had ${scanned_id}"
echo "push-image: ${local_ref} is the scanned image (${scanned_id})"

docker tag "$local_ref" "$ref"
existing="$(remote_config "$ref" || true)"
if [[ -n $existing ]]; then
  [[ $existing == "$scanned_config" ]] \
    || fail "${shown} already exists with configuration ${existing}, not the scanned ${scanned_config}; tags are immutable"
  result="already in the registry (a re-run); nothing pushed"
else
  docker push "$ref"
  result="pushed"
fi

# Read the manifest back from the registry.
pushed_config="$(remote_config "$ref" || true)"
[[ $pushed_config == "$scanned_config" ]] \
  || fail "the registry has configuration ${pushed_config:-<none>} for ${shown}, expected ${scanned_config}"

digest="$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$ref" \
  | grep -F "${registry}/${repository}@" | head -n 1 || true)"
digest="${digest#*@}"
echo "push-image: ${shown} ${result} (${digest:-digest not reported}); configuration ${pushed_config} matches the scanned tar"

if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then
  {
    echo "### Published paynudge-${name}"
    echo
    echo "| | |"
    echo "|---|---|"
    echo "| Repository and tag (registry host left out) | \`${shown}\` |"
    echo "| Result | ${result} |"
    echo "| Digest | \`${digest:-not reported}\` |"
    echo "| Image ID (as scanned) | \`${scanned_id}\` |"
    echo "| Configuration digest (scanned tar = registry) | \`${pushed_config}\` |"
  } >>"$GITHUB_STEP_SUMMARY"
fi
