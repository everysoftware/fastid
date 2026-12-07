#!/bin/sh
# Download a release into the current directory; no source checkout is required.
# Usage: sh install.sh [latest | vX.Y.Z]
set -eu
repo="https://github.com/everysoftware/fastid"
version=${1:-latest}
if [ "$version" = "latest" ]; then
    resolved=$(curl --fail --silent --show-error --location --output /dev/null --write-out '%{url_effective}' "$repo/releases/latest")
    version=${resolved##*/}
fi
case "$version" in
    v[0-9]*.[0-9]*.[0-9]*) ;;
    *) echo "Expected a release tag starting with v (got: $version)" >&2; exit 1 ;;
esac
case "$version" in *[!a-zA-Z0-9.-]*) echo 'Invalid version tag' >&2; exit 1 ;; esac
printf 'Installing FastID %s...\n' "$version"
base="$repo/releases/download/$version"
staging=$(mktemp -d)
trap 'rm -rf "$staging"' EXIT HUP INT TERM
for asset in compose.yaml env.example env.demo.example generate-keys.sh release.json SHA256SUMS; do
    curl --fail --silent --show-error --location "$base/$asset" -o "$staging/$asset"
done
# install.sh is covered by the same release manifest.
curl --fail --silent --show-error --location "$base/install.sh" -o "$staging/install.sh"
if command -v sha256sum >/dev/null 2>&1; then
    (cd "$staging" && sha256sum -c SHA256SUMS)
else
    (cd "$staging" && shasum -a 256 -c SHA256SUMS)
fi
cp "$staging/env.example" .env.example
cp "$staging/env.demo.example" .env.demo.example
for asset in compose.yaml generate-keys.sh release.json SHA256SUMS; do
    cp "$staging/$asset" "$asset"
done
chmod 700 generate-keys.sh
./generate-keys.sh
printf 'Installed FastID %s. Review .env, then run: docker compose pull && docker compose up -d --wait\n' "$version"
