# Configuration reference

FastID reads `.env`, then `.env.local`, together with environment variables. Environment variables take precedence; `.env.local` overrides `.env`. Run the process from the repository root when using relative paths. Most service settings have a `FASTID_` prefix; nested groups use the additional prefix shown below. JSON is used for list or mapping values.

Runtime operational settings — including `FASTID_PUBLIC_URL`, `FASTID_BEHIND_PROXY`, authentication policies, rate limits, branding, legal details, SMTP/Telegram notification delivery, and webhook delivery options — can also be viewed and overridden live in **Admin → Settings → System Settings** (`/admin/system-settings`) without restarting the server. Bootstrap settings (database/Redis URLs, JWT keys, route mount paths, admin credentials, and CORS) remain environment-only.

## Core and secrets

| Variable | Default | Purpose |
| --- | --- | --- |
| `FASTID_ENV` | `prod` | Environment label: `local`, `test`, `dev`, `prod` |
| `FASTID_DEBUG` | `false` | Debug mode |
| `FASTID_BEHIND_PROXY` | `true` | Proxy-header handling |
| `FASTID_PUBLIC_URL` | unset | Canonical external HTTP(S) base URL, including an optional path prefix; no query or fragment |
| `FASTID_API_PATH` | `/api/v1` | API mount path |
| `FASTID_ADMIN_PATH` | `/admin` | Admin mount path |
| `FASTID_FRONTEND_PATH` | empty | Account frontend mount path |
| `FASTID_DEFAULT_LOCALE` | `en` | Default interface language (`en`, `ru`) |
| `FASTID_ADMIN_EMAIL` | `admin@fastid.com` | Admin-panel username |
| `FASTID_ADMIN_PASSWORD` | unset | Admin-panel and bootstrap superuser password; required to enable `/admin` login and auto-create the initial superuser |
| `FASTID_JWT_KEY` | `certs/secret.key` | HMAC/session secret file |
| `FASTID_JWT_PRIVATE_KEY` | `certs/jwt-private.pem` | RSA ID token signing key |
| `FASTID_JWT_PUBLIC_KEY` | `certs/jwt-public.pem` | Matching RSA public key for JWKS |
| `FASTID_JWT_ALGORITHM` | `HS256` | Access/refresh/verification token algorithm |
| `FASTID_JWT_ID_ALGORITHM` | `RS256` | ID token algorithm; discovery advertises RS256 |
| `FASTID_JWT_ACCESS_EXPIRES_IN` | `3600` | Access token lifetime in seconds |
| `FASTID_JWT_REFRESH_EXPIRES_IN` | `43200` | Refresh token lifetime in seconds (12 hours) |
| `FASTID_JWT_VERIFY_TOKEN_EXPIRES_IN` | `300` | Verification token lifetime in seconds |
| `FASTID_AUTHORIZATION_CODE_EXPIRES_IN` | `300` | Authorization code lifetime in seconds |
| `FASTID_VERIFICATION_CODE_EXPIRES_IN` | `300` | OTP lifetime in seconds |
| `FASTID_APP_EXPIRES_IN_SECONDS` | `60` | Application client cache lifetime |

The refresh lifetime above is the effective code default (`30 * 24 * 60` seconds). Set it explicitly if your policy requires another duration.

Password hashing uses Argon2 by default with bcrypt compatibility. Settings include `FASTID_HASH_DEFAULT`, `FASTID_HASH_SCHEMAS`, `FASTID_ARGON2_TIME_COST` (`2`), `FASTID_ARGON2_MEMORY_COST` (`19456` KiB), `FASTID_ARGON2_PARALLELISM` (`1`), `FASTID_ARGON2_SALT_LEN` (`16`) and `FASTID_ARGON2_HASH_LEN` (`32`).

## PostgreSQL and Redis

| Variable | Default | Purpose |
| --- | --- | --- |
| `FASTID_DB_URL` | required | Async SQLAlchemy URL, normally `postgresql+asyncpg://...` |
| `FASTID_DB_ECHO` | `false` | SQL echo |
| `FASTID_DB_POOL_SIZE` | `20` | Requested database connections per worker |
| `FASTID_DB_MAX_OVERFLOW` | `0` | Requested overflow per worker |
| `FASTID_DB_CONNECTION_BUDGET` | `100` | Combined process connection budget |
| `FASTID_DB_WORKERS` | `1` | Worker count; also reads `FASTID_GUNICORN_WORKERS` |
| `FASTID_DB_POOL_RECYCLE` | `3600` | Connection recycle age, seconds |
| `FASTID_DB_POOL_TIMEOUT` | `30` | Pool checkout timeout, seconds |
| `FASTID_DB_POOL_PRE_PING` | `true` | Check connections before use |
| `FASTID_DB_CONNECT_TIMEOUT` | `10` | asyncpg connection timeout, seconds |
| `FASTID_DB_COMMAND_TIMEOUT` | `60` | asyncpg command timeout, seconds |
| `FASTID_REDIS_URL` | local placeholder | Redis URL with credentials; set explicitly |
| `FASTID_REDIS_MAJOR_KEY` | branding service name | Redis key namespace |
| `FASTID_REDIS_POOL_SIZE` | `20` | Connections per process |
| `FASTID_REDIS_POOL_TIMEOUT` | `5` | Pool wait, seconds |
| `FASTID_REDIS_SOCKET_TIMEOUT` | `5` | Socket timeout, seconds |
| `FASTID_REDIS_SOCKET_CONNECT_TIMEOUT` | `5` | Connect timeout, seconds |
| `FASTID_REDIS_HEALTH_CHECK_INTERVAL` | `30` | Connection health-check interval, seconds |

Database pools cap each worker at its share of the connection budget. The container entrypoint passes the resolved Gunicorn worker count to this calculation. Keep headroom for migrations and other database users. Redis pools are per process; there is no corresponding combined Redis connection budget. `FASTID_REDIS_SOCKET_KEEPALIVE` and `FASTID_REDIS_RETRY_ON_TIMEOUT` default to `true`.

The base Compose file accepts `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, optional `POSTGRES_USER`/`POSTGRES_DB` (both `fastid`) and optional URL overrides. It builds internal service URLs automatically.

## Rate limiting

All rate-limit settings can be set via environment variables or tuned live in **Admin → Settings → System Settings**.

| Variable | Default | Purpose |
| --- | --- | --- |
| `FASTID_RATE_LIMIT_ENABLED` | `true` (`false` in `test`) | Enable Redis-backed rate limiting on auth and OTP endpoints |
| `FASTID_RATE_LIMIT_WINDOW_SECONDS` | `60` | Sliding window duration in seconds (`10`–`3600`) |
| `FASTID_RATE_LIMIT_REGISTER_MAX` | `5` | Max registration attempts per IP or email per window |
| `FASTID_RATE_LIMIT_LOGIN_MAX` | `10` | Max password, passkey, or MFA login attempts per IP or account per window |
| `FASTID_RATE_LIMIT_OTP_MAX` | `5` | Max OTP send or verification attempts per IP or contact per window |
| `FASTID_RATE_LIMIT_TOKEN_MAX` | `30` | Max OAuth `/api/v1/token` requests per IP per window |

## Other settings

| Group | Variables and documentation |
| --- | --- |
| SMTP | `FASTID_SMTP_ENABLED`, `FASTID_SMTP_HOST`, `FASTID_SMTP_PORT`, `FASTID_SMTP_SSL`, `FASTID_SMTP_AUTH`, `FASTID_SMTP_USERNAME`, `FASTID_SMTP_PASSWORD`, `FASTID_SMTP_FROM_EMAIL`; [notifications](notifications.md) |
| Telegram delivery | `FASTID_TELEGRAM_NOTIFICATION_ENABLED`, `FASTID_TELEGRAM_BOT_TOKEN`; [notifications](notifications.md) |
| Contact priority | `FASTID_CONTACT_PRIORITY`, default `{"telegram":0,"email":1}` |
| API CORS | `FASTID_CORS_ORIGINS`, default `["*"]`; `FASTID_CORS_ORIGIN_REGEX`, default unset |
| Branding | `FASTID_BRANDING_*`; [customization](customization.md) |
| Legal | `FASTID_LEGAL_*`; [policies](customization.md#terms-and-privacy) |
| Telemetry | `FASTID_METRICS_ENABLED`, `FASTID_TRACING_ENABLED`, `FASTID_OTLP_ENDPOINT`, `FASTID_BRANDING_SERVICE_NAME`, `FASTID_ENVIRONMENT`; [observability](observability.md) |
| Webhooks | `FASTID_WEBHOOK_*`; [webhooks](webhooks.md) |

Social-provider credentials are stored in the database through the admin panel; they are not read from environment variables.

## Container process

The production entrypoint supports `FASTID_GUNICORN_WORKERS` (CPU count by default), `FASTID_GUNICORN_APP` (`fastid.core.app:core_app`), `FASTID_GUNICORN_WORKER_CLASS`, `FASTID_GUNICORN_BIND` (`0.0.0.0:8000`), `FASTID_GUNICORN_WORKER_CONNECTIONS` (`1000`), `FASTID_GUNICORN_BACKLOG` (`4096`), `FASTID_GUNICORN_TIMEOUT` (`120`), `FASTID_GUNICORN_GRACEFUL_TIMEOUT` (`30`), `FASTID_GUNICORN_KEEP_ALIVE` (`30`), `FASTID_GUNICORN_MAX_REQUESTS` (`10000`) and `FASTID_GUNICORN_MAX_REQUESTS_JITTER` (`2000`). Timeouts are seconds.

The development entrypoint uses `FASTID_UVICORN_APP`, `FASTID_UVICORN_HOST`, `FASTID_UVICORN_PORT` and `FASTID_UVICORN_RELOAD` (defaults: core app, `0.0.0.0`, `8000`, `1`). These control the container process; manually running Uvicorn uses its CLI arguments.
