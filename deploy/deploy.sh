#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
cd /opt/fastid
exec 9>/opt/fastid/deploy.lock
flock -n 9 || { echo 'Another deployment is running' >&2; exit 1; }
sha=${1:?Expected release SHA}
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || exit 2
source_dir=${2:-/opt/fastid/source}
if [[ $# == 1 ]]; then
    if [[ ! -d "$source_dir/.git" ]]; then
        git clone https://github.com/everysoftware/fastid.git "$source_dir"
    fi
    git -C "$source_dir" fetch --prune origin master
    [[ $(git -C "$source_dir" rev-parse origin/master) == "$sha" ]] || { echo 'Release must be current master' >&2; exit 2; }
    git -C "$source_dir" checkout --detach "$sha"
fi
backup="/opt/fastid/backups/$(date -u +%Y%m%dT%H%M%SZ)-$sha"
mkdir -p "$backup"
cp compose.yaml "$backup/compose.yaml"
for file in .env .env.demo .release.env; do
    if [[ -f "$file" ]]; then cp "$file" "$backup/$file"; fi
done
docker inspect --format '{{.Image}}' fastid-fastid-app-1 > "$backup/previous-image" 2>/dev/null || true
docker build --target prod -f "$source_dir/docker/Dockerfile" -t "fastid-local:$sha" "$source_dir"
docker build --target demo -f "$source_dir/docker/Dockerfile" -t "fastid-demo-local:$sha" "$source_dir"
docker exec platform-postgres-1 sh -c 'pg_dump -U "$POSTGRES_USER" -Fc fastid' > "$backup/database.dump"
[[ -s "$backup/database.dump" ]]
# Preserve the existing application environment and token signing keys.
chmod 600 .env
touch .env.demo
chmod 600 .env.demo
cp "$source_dir/deploy/compose.yaml" compose.yaml
printf 'FASTID_RELEASE=%s\n' "$sha" > .release.env
compose=(docker compose --env-file .env --env-file .release.env -f compose.yaml)
# Run migrations once, before replacing the serving container.
"${compose[@]}" run --rm --no-deps --entrypoint alembic fastid-app upgrade head
"${compose[@]}" run --rm --no-deps -e PYTHONPATH=/opt/fastid --entrypoint python -v "$source_dir/deploy/seed_demo.py:/seed_demo.py:ro" -v /opt/fastid:/deploy-output fastid-app /seed_demo.py
"${compose[@]}" up -d --wait --wait-timeout 180 --remove-orphans
curl --fail --silent --output /dev/null http://127.0.0.1:8012/readiness
curl --fail --silent --output /dev/null http://127.0.0.1:8742/
printf '%s\n' "$sha" > deployed-sha
printf 'Deployment healthy: %s; backup: %s\n' "$sha" "$backup"
