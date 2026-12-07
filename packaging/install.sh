#!/bin/sh
# Download a release into the current directory; no source checkout is required.
set -eu
version=${1:?Usage: sh install.sh vX.Y.Z (or vX.Y.Z-rc.N)}
case "$version" in
    v[0-9]*.[0-9]*.[0-9]*) ;;
    *) echo 'Expected a version tag starting with v' >&2; exit 1 ;;
esac
case "$version" in *[!a-zA-Z0-9.-]*) echo 'Invalid version tag' >&2; exit 1 ;; esac
base="https://github.com/everysoftware/fastid/releases/download/$version"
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
printf '%s\n' 'Installed. Review .env, then run: docker compose pull && docker compose up -d --wait'
