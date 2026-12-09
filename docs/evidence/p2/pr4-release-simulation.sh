#!/usr/bin/env bash
# Local simulation of release.yml: the `scan` job for each image, then the `push` job against a
# throw-away registry on 127.0.0.1 (nothing leaves the machine; no GHCR, no credentials).
set -euo pipefail
cd /mnt/d/Project-Devops/PayNudge
sha="$(git rev-parse HEAD)"
work=/tmp/pr4/sim
rm -rf "$work"
mkdir -p "$work/runner-temp/images" "$work/artifacts"
export IMAGES_DIR="$work/runner-temp/images"   # as the workflow sets it from RUNNER_TEMP
export RELEASE_REGISTRY_INSECURE=1             # the local test registry speaks plain HTTP
echo "== release simulation for commit $sha =="
echo "IMAGES_DIR=$IMAGES_DIR"

for image in api worker web; do
  echo
  echo "################ scan ($image) ################"
  start=$SECONDS
  make build IMAGE_NAMES="$image" IMAGE_TAG="$sha"
  make scan-images IMAGE_NAMES="$image" IMAGE_TAG="$sha"
  make sbom IMAGE_NAMES="$image" IMAGE_TAG="$sha"
  echo "scan ($image): passed in $((SECONDS - start)) s"
  ls -l "reports/sbom-$image.spdx.json" "$IMAGES_DIR/$image.tar" "$IMAGES_DIR/$image.tar.id"
  jq -r '"SBOM name=\(.name) packages=\(.packages | length) spdxVersion=\(.spdxVersion)"' "reports/sbom-$image.spdx.json"
  # "upload-artifact": the tar and its ID file, nothing else
  mkdir -p "$work/artifacts/image-paynudge-$image"
  cp "$IMAGES_DIR/$image.tar" "$IMAGES_DIR/$image.tar.id" "$work/artifacts/image-paynudge-$image/"
done

echo
echo "################ push (local registry on 127.0.0.1:5000) ################"
docker rm -f pr4-registry >/dev/null 2>&1 || true
docker run --detach --name pr4-registry --publish 127.0.0.1:5000:5000 "$REGISTRY_IMAGE" >/dev/null
trap 'docker rm -f pr4-registry >/dev/null' EXIT
sleep 2
for image in api worker web; do
  echo
  echo "---- push ($image) ----"
  # A fresh runner has no images: remove the locally built tag so the push must come from the tar.
  docker image rm "paynudge-$image:$sha" >/dev/null
  if docker image inspect "paynudge-$image:$sha" >/dev/null 2>&1; then echo "still present?" >&2; exit 1; fi
  RELEASE_REGISTRY=localhost:5000 bash .github/scripts/push-image.sh \
    "$work/artifacts/image-paynudge-$image" "$image" "$sha" Example-Owner
done

echo
echo "################ registry contents ################"
for image in api worker web; do
  printf 'example-owner/paynudge-%s tags: ' "$image"
  curl -fsS "http://127.0.0.1:5000/v2/example-owner/paynudge-$image/tags/list" | jq -c .tags
done

echo
echo "################ negative: a tar that is not the scanned image ################"
neg="$work/artifacts/tampered"
mkdir -p "$neg"
cp "$work/artifacts/image-paynudge-api/api.tar" "$neg/"
echo "sha256:0000000000000000000000000000000000000000000000000000000000000000" >"$neg/api.tar.id"
if RELEASE_REGISTRY=localhost:5000 bash .github/scripts/push-image.sh "$neg" api "$sha" Example-Owner; then
  echo "NEGATIVE TEST FAILED: a mismatched image was pushed" >&2; exit 1
else
  echo "negative test: push refused as expected (exit $?)"
fi
