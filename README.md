<p align="center">
  <img src="img/logo_text.png" alt="FastID" width="300">
</p>

# One account for your applications

FastID is a self-hosted authentication service built with FastAPI, SQLAlchemy, PostgreSQL and Redis. Give your applications an OAuth login flow and your users a dedicated place to manage their identity.

[Try FastID](https://fastid-demo.evsoft.dev) · [OAuth demo](https://fastid-playground.evsoft.dev) · [Documentation](https://fastid.evsoft.dev/) · [Source](https://github.com/everysoftware/fastid)

![FastID sign in](docs/docs/img/screenshots/login.png)

## What FastID includes

- **OAuth and OpenID Connect:** Authorization Code with PKCE S256, explicit consent, selective email/name sharing, refresh tokens, discovery and RSA public keys through JWKS. The token API also implements password and client credentials grants.
- **Account pages:** registration, email/password login, recovery, profile names and photo, email/password changes, connected providers and account deletion. Sensitive account changes use OTP verification.
- **Social login:** Google, Yandex, VK and Telegram, enabled and configured in the admin panel.
- **An administration workspace:** users, OAuth applications, connected accounts, notification templates, webhooks, delivery records and version history. User Tools can create users, generate signed tokens and impersonate active accounts. App Tools registers OAuth clients, issues application JWTs and rotates client secrets.
- **Application identity on consent:** name, logo, description, callback destination and links to the application's homepage, privacy policy and terms.
- **English and Russian interfaces:** language selection, remembered preference and browser-language detection.
- **Notifications and integrations:** SMTP and Telegram messages, editable templates and signed webhooks for account events.
- **Operations:** health endpoints, Prometheus metrics, OpenTelemetry traces and correlated logs. Branding, public URL and legal-page settings are configurable.

![Profile](docs/docs/img/screenshots/profile.png)

## Run locally

Install Docker with Compose, curl and OpenSSL. Download a versioned [release](https://github.com/everysoftware/fastid/releases) into an empty directory; no source checkout or image build is required:

```bash
mkdir fastid && cd fastid
# Set this to a published release tag (including prereleases when testing).
VERSION=v0.1.0-rc.2
curl -fL "https://github.com/everysoftware/fastid/releases/download/$VERSION/install.sh" -o install.sh
sh install.sh "$VERSION"
docker compose pull
docker compose up -d --wait
```

The installer checks release asset checksums, creates `.env` and signing keys, and preserves existing credentials on upgrades. Each release Compose file pins FastID and playground images by immutable digest. Review `.env` before starting: set the public URL and administrator email; use an SMTP provider for real email delivery.

Open [FastID](http://localhost:8012), the [admin panel](http://localhost:8012/admin/) and [API reference](http://localhost:8012/api/v1/docs). Administrator credentials are in `.env`; local email appears in [Mailpit](http://localhost:8025). The container applies database migrations on startup. PostgreSQL and Redis use persistent volumes.

To upgrade, back up PostgreSQL and signing keys, rerun the installer with the new release tag in the same directory, then run `docker compose pull && docker compose up -d --wait`. See the [setup guide](https://fastid.evsoft.dev/tutorial/setup/) for the optional playground, source development and storage details.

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

`openid` shares an identifier. `email` and `name` add the corresponding fields; `offline_access` permits refresh tokens. Optional permissions start unchecked on the consent page. Read the returned `scope` and handle missing optional data. Delegated OAuth tokens cannot manage the user's FastID account or photo.

The demo keeps tokens in process memory and uses an opaque browser session cookie. Run one worker. Restarting clears demo sessions; demo logout does not revoke tokens or end the FastID session. The minimal [HTTPX and FastLink examples](examples/basic/) demonstrate state validation and PKCE. See the [examples guide](examples/README.md) for all scenarios.

## Manage and customize

![Administration](docs/docs/img/screenshots/admin.png)

Configure providers and application identity in the admin panel. Change notification templates in the database, page templates in `templates/pages/`, and assets in `static/`. Deployment-wide branding uses `FASTID_BRANDING_*`; the user interface supports `en` and `ru` through `FASTID_DEFAULT_LOCALE` and the language selector.

FastID serves its own `/terms` and `/privacy` pages separately from each client's documents. They are marked as drafts by default: configure the operator, contact and policy content for your installation before publishing them.

Learn more: [account management](https://fastid.evsoft.dev/tutorial/accounts/) · [OAuth integration](https://fastid.evsoft.dev/tutorial/oauth/) · [configuration](https://fastid.evsoft.dev/tutorial/configuration/) · [security boundaries](https://fastid.evsoft.dev/tutorial/security/).

## Performance

Published [M2M token measurements](https://fastid.evsoft.dev/performance/) include source data, trial counts and limitations. In the December 4, 2026 local ARM64 study, FastID recorded 3,803 successful token requests/s at a one-CPU IAM quota (one included trial), and 10,706 at four CPUs (median of two trials). These fixed-concurrency HS256 `client_credentials` observations do not measure interactive login or maximum capacity. The [full comparison](https://fastid.evsoft.dev/performance/) includes Keycloak, Authentik's observed failure condition, native token-policy differences and reproducible evidence.

## Development

Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/) are required for source development. Install dependencies with `uv sync --locked`, then install Git hooks with `uv run --locked pre-commit install --hook-type pre-commit --hook-type pre-push`. Before committing or pushing, run `uv run --locked mypy .`, `uv run --locked pre-commit run --all-files` and `uv run --locked pytest . -m "not slow"`. Build this documentation with `uv run --locked --group docs mkdocs build --strict -f docs/mkdocs.yml`. See the [setup guide](https://fastid.evsoft.dev/tutorial/setup/) before running the server outside Compose.

Licensed under [MIT](LICENSE).
