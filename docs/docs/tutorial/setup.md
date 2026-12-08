# Run FastID

## Install a release with Compose

Published images currently target Linux AMD64. Install Docker with Compose, curl and OpenSSL. Run the installer in an empty directory to download the latest stable release from [GitHub Releases](https://github.com/everysoftware/fastid/releases/latest):

```bash
mkdir fastid && cd fastid
curl -fsSL https://github.com/everysoftware/fastid/releases/latest/download/install.sh | sh
# Review .env: public URL, administrator email and SMTP settings.
docker compose pull && docker compose up -d --wait
```

To install a specific tag or prerelease (for example `-rc.1`), pass it as an argument: `curl -fsSL https://github.com/everysoftware/fastid/releases/latest/download/install.sh | sh -s -- v1.0.0`.

The installer downloads `compose.yaml`, environment examples, key initialization script and `release.json`, verifies `SHA256SUMS`, and generates secrets and signing keys on first installation. Existing `.env` and keys survive upgrades. The Compose file contains immutable FastID and playground image digests: servers do not clone or build source code.

| Service | Local URL |
| --- | --- |
| Account pages | `http://localhost:8012` |
| Administration | `http://localhost:8012/admin/` |
| Swagger UI | `http://localhost:8012/api/v1/docs` |
| Optional playground | `http://localhost:8742` |

Use the admin credentials from `.env`. An admin login is separate from a user's FastID account. SMTP is optional and disabled by default (`FASTID_SMTP_ENABLED=false`) in the release Compose stack; configure an SMTP provider in `.env` or the admin panel to send email to users. Ports bind to loopback by default; place your HTTPS reverse proxy in front of FastID and set `FASTID_PUBLIC_URL` to its canonical address.

PostgreSQL and Redis use persistent named volumes. Keys are mounted from `certs/`; back them up and keep them stable across restarts. Stop services with `docker compose down`; adding `-v` deletes database volumes. Container startup applies database migrations before serving requests.

## Optional OAuth playground

Create an OAuth application in the admin panel and register `http://localhost:8742/callback` as its callback. Then:

```bash
cp .env.demo.example .env.demo
chmod 600 .env.demo
# Set FASTID_DEMO_CLIENT_ID and FASTID_DEMO_CLIENT_SECRET in .env.demo.
docker compose --profile playground up -d
```

The playground uses an internal Compose address for server requests while preserving the public issuer and browser URLs. For remote installations, update the provider and callback URLs in `.env.demo` and register the exact public callback in FastID. The playground uses one worker and stores sessions in memory; restarting clears sessions.

## Upgrade and versioning

Back up PostgreSQL, `.env`, `.env.demo` and `certs/`. In the same installation directory, rerun the installer (optionally passing a target tag with `sh -s -- vX.Y.Z`), review the release notes, then run `docker compose pull && docker compose up -d --wait`. The installer replaces release files and environment examples while preserving your actual configuration and keys. Database migrations may require a database restore to roll back; changing the image alone does not undo a migration.

Releases use `vMAJOR.MINOR.PATCH`, with optional prerelease suffixes. Docker tags `MAJOR.MINOR.PATCH` and `MAJOR.MINOR.PATCH-playground` are versioned; only stable releases update the application aliases `MAJOR`, `MAJOR.MINOR` and `latest`. Release assets always use image digests. `release.json` records both image references and the source commit; `SHA256SUMS` covers the downloadable assets.

## Develop with Compose

Source development requires a checkout. Generate local credentials and keys with the same initialization script:

```bash
git clone https://github.com/everysoftware/fastid.git
cd fastid
cp packaging/env.example .env.example
sh packaging/generate-keys.sh
docker compose -f compose.yml -f compose-dev.yml up -d --build --wait
```

The development override builds this checkout and mounts code, templates and static assets. It publishes PostgreSQL on `localhost:5412`, Redis on `localhost:6312`, and adds Mailpit (`http://localhost:8025`) with SMTP enabled for local email testing. Use the release bundle for installations that must run published images.

## Run Python from source

Use Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/). Create the keys and `.env` above, start dependencies, and point the local process at their published ports:

```bash
uv sync --locked
docker compose -f compose.yml -f compose-dev.yml up -d postgres redis mailpit --wait
```

Add the following to `.env.local`, substituting the passwords from `.env`:

```dotenv
FASTID_DB_URL=postgresql+asyncpg://fastid:YOUR_POSTGRES_PASSWORD@localhost:5412/fastid
FASTID_REDIS_URL=redis://:YOUR_REDIS_PASSWORD@localhost:6312/0
FASTID_SMTP_ENABLED=true
FASTID_SMTP_HOST=localhost
FASTID_SMTP_PORT=1025
FASTID_PUBLIC_URL=http://localhost:8012
```

```bash
uv run --locked alembic upgrade head
uv run --locked uvicorn fastid.core.app:core_app --host localhost --port 8012 --reload
```

Run from the repository root so relative key, template and asset paths resolve. Avoid running the Compose application on port 8012 at the same time.

## Next steps

[Create an OAuth application](get_started.md), configure [social providers](social.md) and choose [notification delivery](notifications.md). Before operating a public service, configure its canonical public URL, secrets, operator policies and storage lifecycle; see [configuration](configuration.md) and [security](security.md).
