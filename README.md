<p align="center">
  <img src="img/logo_text.png" alt="FastID" width="300">
</p>

# One account for your applications

FastID is a self-hosted authentication service built with FastAPI, SQLAlchemy, PostgreSQL and Redis. Give your applications an OAuth login flow and your users a dedicated place to manage their identity.

[Try FastID](https://fastid.evsoft.dev) · [OAuth demo](https://fastid-demo.evsoft.dev) · [Documentation](https://everysoftware.github.io/fastid/) · [Source](https://github.com/everysoftware/fastid)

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

You need Docker with Compose and OpenSSL. Clone the repository, create local secrets, and start the development Compose stack:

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

Open [FastID](http://localhost:8012), the [admin panel](http://localhost:8012/admin/) and [API reference](http://localhost:8012/api/v1/docs). Use the admin credentials from `.env`. Local notification email is captured in [Mailpit](http://localhost:8025). The container applies database migrations on startup.

For the published image, `docker compose up -d --wait` uses the base Compose file. See the [setup guide](https://everysoftware.github.io/fastid/tutorial/setup/) for source execution, configuration and storage details.

## Connect an application

Create an app under **Admin → Settings → Apps** and register its exact callback URL. For the interactive demo, use `http://localhost:8742/callback`. Copy the app's client ID and secret into `.env.demo`:

```bash
poetry install
cp examples/demo/.env.example .env.demo
chmod 600 .env.demo
# Set FASTID_DEMO_CLIENT_ID and FASTID_DEMO_CLIENT_SECRET in .env.demo
poetry run uvicorn examples.demo.app:app --host localhost --port 8742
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

Learn more: [account management](https://everysoftware.github.io/fastid/tutorial/accounts/) · [OAuth integration](https://everysoftware.github.io/fastid/tutorial/oauth/) · [configuration](https://everysoftware.github.io/fastid/tutorial/configuration/) · [security boundaries](https://everysoftware.github.io/fastid/tutorial/security/).

## Development

Python 3.12+ and Poetry are required for source development. Install dependencies with `poetry install`, then install Git hooks with `poetry run pre-commit install --hook-type pre-commit --hook-type pre-push`. Before committing or pushing, run `poetry run mypy .`, `poetry run pre-commit run --all-files` and `poetry run pytest . -m "not slow"`. Build this documentation with `poetry run mkdocs build --strict -f docs/mkdocs.yml`. See the [setup guide](https://everysoftware.github.io/fastid/tutorial/setup/) before running the server outside Compose.

Licensed under [MIT](LICENSE).
