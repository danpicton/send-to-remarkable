#!/usr/bin/env bash
# Fail if an image has HIGH or CRITICAL vulnerabilities that have a fix.
#
#   scripts/scan-image.sh image.tar                   # from `docker save`
#   scripts/scan-image.sh registry/name:tag [os/arch] # public published image
set -euo pipefail

target=${1:?Usage: scan-image.sh <image.tar | image reference> [platform]}
platform=${2:-linux/amd64}
root=$(cd "$(dirname "$0")/.." && pwd)

trivy=$(sed -n 's/^FROM //p' "$root/.github/trivy/Dockerfile")
if [[ ! "$trivy" =~ ^ghcr\.io/aquasecurity/trivy:[^@[:space:]]+@sha256:[0-9a-f]{64}$ ]]; then
  echo 'The Trivy image must be pinned as ghcr.io/aquasecurity/trivy:tag@sha256:digest.' >&2
  exit 1
fi

# The Docker socket is deliberately not mounted.
run=(docker run --rm)
args=(image --scanners vuln --severity 'HIGH,CRITICAL' --ignore-unfixed --exit-code 1 --no-progress)
if [[ -f "$target" ]]; then
  run+=(--volume "$(realpath "$target"):/image.tar:ro")
  args+=(--input /image.tar)
else
  args+=(--image-src remote --platform "$platform" "$target")
fi
exec "${run[@]}" "$trivy" "${args[@]}"
