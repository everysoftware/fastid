# Run FastID

## Local Compose stack

Install Docker with Compose and OpenSSL, then clone the source:

```bash
git clone https://github.com/everysoftware/fastid.git
cd fastid
mkdir -p certs
openssl rand -hex 32 > certs/secret.key
openssl genrsa -out certs/jwt-private.pem 2048
openssl rsa -in certs/jwt-private.pem -pubout -out certs/jwt-public.pem
cat > .env <<EOF
POSTGRES_PASSWORD=$(openssl rand -hex 24)
REDIS_PASSWORD=$(openssl rand -hex 24)
FASTID_ADMIN_EMAIL=admin@example.com
FASTID_ADMIN_PASSWORD=$(openssl rand -hex 24)
FASTID_PUBLIC_URL=http://localhost:8012
EOF
chmod 600 .env certs/*
docker compose -f compose.yml -f compose-dev.yml up -d --build --wait
```

The development override builds this checkout and mounts code, templates and static assets. The base file alone (`docker compose up -d --wait`) runs `everysoftware/fastid:latest`. Both run PostgreSQL, Redis and Mailpit; the FastID entrypoint runs `alembic upgrade head` before serving requests.

| Service | Local URL or port |
| --- | --- |
| Account pages | `http://localhost:8012` |
| Administration | `http://localhost:8012/admin/` |
| Swagger UI | `http://localhost:8012/api/v1/docs` |
| Mailpit inbox (development override) | `http://localhost:8025` |
| PostgreSQL (development override) | `localhost:5412` |
| Redis (development override) | `localhost:6312` |

Use the admin credentials from `.env`. An admin login is separate from a user's FastID account. SMTP goes to Mailpit by default in Compose, so local verification codes appear in its inbox.

Stop with `docker compose -f compose.yml -f compose-dev.yml down`. PostgreSQL data stays in the `pg_data` volume. The current Compose file does not configure persistent Redis storage: temporary codes, consent requests and cached data can disappear when Redis is recreated. Keys are mounted from `certs/`; keep them stable across restarts.

## Run Python from source

Use Python 3.12+ and Poetry. Create the keys and `.env` above, start dependencies, and point the local process at their published ports:

```bash
poetry install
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
poetry run alembic upgrade head
poetry run uvicorn fastid.core.app:core_app --host localhost --port 8012 --reload
```

Run from the repository root so relative key, template and asset paths resolve. Avoid running the Compose application on port 8012 at the same time.

## Next steps

[Create an OAuth application](get_started.md), configure [social providers](social.md) and choose [notification delivery](notifications.md). Before operating a public service, configure its canonical public URL, secrets, operator policies and storage lifecycle; see [configuration](configuration.md) and [security](security.md).
