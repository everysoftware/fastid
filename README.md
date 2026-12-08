<p align="center">
  <img src="img/logo_text.png" alt="FastID" width="300">
</p>

# One account for your applications

FastID is a self-hosted authentication service built with FastAPI, SQLAlchemy, PostgreSQL and Redis. Give your applications an OAuth login flow and your users a dedicated place to manage their identity.

[Try FastID](https://getfastid.tizerva.com) · [OAuth demo](https://playfastid.tizerva.com) · [Documentation](https://fastid.tizerva.com/) · [Source](https://github.com/everysoftware/fastid)

![FastID sign in](docs/docs/img/screenshots/login.png)

## What FastID includes

- **OAuth and OpenID Connect:** Authorization Code with PKCE S256, explicit consent, selective email/name sharing, refresh tokens, discovery and RSA public keys through JWKS. The token API also implements password and client credentials grants.
- **Account pages & MFA:** registration, email/password login, passwordless **Passkeys (WebAuthn / FIDO2)**, **TOTP 2FA** (Google Authenticator and compatible apps) with one-time recovery codes, account recovery, profile names and photo, email/password changes, connected providers and account deletion. Sensitive account changes use OTP verification.
- **Social login:** Google, Yandex, VK and Telegram, enabled and configured in the admin panel.
- **An administration workspace:** users (including **Reset 2FA** and **Reset Passkeys**), OAuth applications, connected accounts, a **visual Email & Telegram template editor** with live preview, webhooks, delivery records and version history. User Tools can create users, generate signed tokens and impersonate active accounts. App Tools registers OAuth clients, issues application JWTs and rotates client secrets.
- **Application identity on consent:** name, logo, description, callback destination and links to the application's homepage, privacy policy and terms.
- **English and Russian interfaces:** language selection, remembered preference and browser-language detection.
- **Notifications and integrations:** SMTP and Telegram messages, editable templates and signed webhooks for account events.
- **Operations:** health endpoints, Prometheus metrics, OpenTelemetry traces and correlated logs. Branding, public URL and legal-page settings are configurable.

![Profile](docs/docs/img/screenshots/profile.png)

## Run locally

Install Docker with Compose, curl and OpenSSL. Download the latest [release](https://github.com/everysoftware/fastid/releases/latest) into an empty directory; no source checkout or image build is required:

```bash
mkdir fastid && cd fastid
curl -fsSL https://github.com/everysoftware/fastid/releases/latest/download/install.sh | sh
docker compose pull && docker compose up -d --wait
```

To install a specific version or prerelease, pass the tag to the installer (for example `... | sh -s -- v1.0.0`). The installer checks release asset checksums, creates `.env` and signing keys, and preserves existing credentials on upgrades. Each release Compose file pins FastID and playground images by immutable digest. Review `.env` before starting: set the public URL and administrator email. SMTP is optional and disabled by default (`FASTID_SMTP_ENABLED=false`); configure an SMTP provider if you want email notifications and email OTP delivery.

Open [FastID](http://localhost:8012), the [admin panel](http://localhost:8012/admin/) and [API reference](http://localhost:8012/api/v1/docs). Administrator credentials are in `.env`. The container applies database migrations on startup. PostgreSQL and Redis use persistent volumes.

To upgrade, back up PostgreSQL and signing keys, rerun the installer in the same directory, then run `docker compose pull && docker compose up -d --wait`. See the [setup guide](https://fastid.tizerva.com/tutorial/setup/) for the optional playground, source development and storage details.

## Connect an application

Create an app under **Admin → Settings → Apps** and register its exact callback URL. For the interactive demo, use `http://localhost:8742/callback`. Copy the app's client ID and secret into `.env.demo`:

```bash
cp .env.demo.example .env.demo
chmod 600 .env.demo
# Set FASTID_DEMO_CLIENT_ID and FASTID_DEMO_CLIENT_SECRET in .env.demo
docker compose --profile playground up -d
```

Open [the local demo](http://localhost:8742). Request optional permissions and choose which ones to allow in FastID. The demo compares requested and granted scopes, fetches userinfo, verifies ID tokens through JWKS, refreshes tokens and displays discovery and session diagnostics.

![Application consent](docs/docs/img/screenshots/consent.png)
![Interactive OAuth demo](docs/docs/img/screenshots/demo.png)

`openid` shares an identifier. `email` and `name` are preselected by default and can be toggled off on the consent page; `offline_access` permits refresh tokens and starts unchecked. Read the returned `scope` and handle missing optional data. Delegated OAuth tokens cannot manage the user's FastID account or photo.

The demo keeps tokens in process memory and uses an opaque browser session cookie. Run one worker. Restarting clears demo sessions; demo logout does not revoke tokens or end the FastID session. The minimal [HTTPX and FastLink examples](examples/basic/) demonstrate state validation and PKCE. See the [examples guide](examples/README.md) for all scenarios.

## Manage and customize

![Administration](docs/docs/img/screenshots/admin.png)

Configure providers and application identity in the admin panel. Change notification templates in the database, page templates in `templates/pages/`, and assets in `static/`. Deployment-wide branding uses `FASTID_BRANDING_*`; the user interface supports `en` and `ru` through `FASTID_DEFAULT_LOCALE` and the language selector.

FastID serves its own `/terms` and `/privacy` pages separately from each client's documents. They are marked as drafts by default: configure the operator, contact and policy content for your installation before publishing them.

Learn more: [account management](https://fastid.tizerva.com/tutorial/accounts/) · [OAuth integration](https://fastid.tizerva.com/tutorial/oauth/) · [configuration](https://fastid.tizerva.com/tutorial/configuration/) · [security boundaries](https://fastid.tizerva.com/tutorial/security/).

## Performance

Published [M2M token measurements](https://fastid.tizerva.com/performance/) include source data, trial counts and limitations. In the December 4, 2026 local ARM64 study, FastID recorded 3,803 successful token requests/s at a one-CPU IAM quota (one included trial), and 10,706 at four CPUs (median of two trials). These fixed-concurrency HS256 `client_credentials` observations do not measure interactive login or maximum capacity. The [full comparison](https://fastid.tizerva.com/performance/) includes Keycloak, Authentik's observed failure condition, native token-policy differences and reproducible evidence.

## Development

Requires **Python 3.12+**, **[uv](https://docs.astral.sh/uv/getting-started/installation/)**, and **Docker with Compose**.

### 1. Clone and install dependencies

```bash
git clone https://github.com/everysoftware/fastid.git
cd fastid
uv sync --locked
uv run --locked pre-commit install --hook-type pre-commit --hook-type pre-push
```

### 2. Initialize credentials and start local services

Generate `.env` and RSA signing keys in `certs/`, then start the backing services (PostgreSQL on `:5412`, Redis on `:6312`, Mailpit on `:8025` / `:1025`) or the full development Compose stack:

```bash
cp packaging/env.example .env.example
sh packaging/generate-keys.sh

# Backing services only (for running pytest or uvicorn locally)
docker compose -f compose.yml -f compose-dev.yml up -d postgres redis mailpit --wait

# Or run FastID inside Compose with live code mounts on http://localhost:8012
docker compose -f compose.yml -f compose-dev.yml up -d --build --wait
```

To run the test suite or `uvicorn` directly on the host, add the generated `.env` passwords to `.env.local`:

```dotenv
FASTID_DB_URL=postgresql+asyncpg://fastid:<POSTGRES_PASSWORD>@localhost:5412/fastid
FASTID_REDIS_URL=redis://:<REDIS_PASSWORD>@localhost:6312/0
FASTID_TEST_DB_URL=postgresql+asyncpg://fastid:<POSTGRES_PASSWORD>@localhost:5412/fastid
FASTID_TEST_REDIS_URL=redis://:<REDIS_PASSWORD>@localhost:6312/0
```

See the [setup guide](https://fastid.tizerva.com/tutorial/setup/#run-python-from-source) for running migrations and `uvicorn` outside Compose.

### 3. Run checks and tests

Before committing or opening a pull request, run:

```bash
uv run --locked mypy .
uv run --locked pre-commit run --all-files
uv run --locked pytest . -m "not slow"
```

Useful `Makefile` shortcuts: `make lint` (auto-fix with Ruff and codespell), `make static` (`mypy`), `make test`, and `make testcov`.

### 4. Build documentation

```bash
uv sync --locked --group docs
uv run --locked --group docs mkdocs build --strict -f docs/mkdocs.yml
uv run --locked --group docs mkdocs build --strict -f docs/mkdocs.ru.yml
```

### 5. Contributing

- Target pull requests to `master` and use [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `chore:`) so Release Please can automate versioning and changelogs.
- When updating user-facing documentation, keep both English (`docs/docs/`) and Russian (`docs/translations/ru/`) in sync.

## License

Licensed under [MIT](LICENSE).
