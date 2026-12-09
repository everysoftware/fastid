# Social login

FastID includes built-in integrations for **Google**, **Yandex**, **VK** and **Telegram**, and also supports **custom OAuth 2.0 / OpenID Connect (OIDC) providers** (such as Keycloak, Authentik, GitLab, Okta, or Auth0). Built-in providers are seeded disabled. All provider credentials and custom provider definitions are stored in the database and managed from **Admin → Settings → OAuth Providers**; provider credentials are not read from environment variables.

## Admin OAuth Providers panel

Open **Admin → Settings → OAuth Providers** (`/admin/oauth-providers`) to manage both built-in and custom identity providers:

- **Built-in Providers Grid**: Shows Google, Yandex, VK, and Telegram with brand icons, protocol badges (`OIDC` / `OAuth 2.0`), status pills (`Active`, `Configured (Disabled)`, `Not configured`), one-click copyable Redirect URIs, quick Enable/Disable toggles, and an inline **Configure** drawer to enter **Client ID** and **Client Secret** (leaving **Client Secret** blank on edit preserves the existing secret).
- **Custom Providers Section**: Create, edit, toggle, or delete custom OAuth 2.0 / OIDC providers with automatic OIDC discovery or manual endpoints.

Register the callback URI for your actual public FastID URL:

| Provider | Default local callback |
| --- | --- |
| Google | `http://localhost:8012/api/v1/oauth/callback/google` |
| Yandex | `http://localhost:8012/api/v1/oauth/callback/yandex` |
| VK | `http://localhost:8012/api/v1/oauth/callback/vk` |
| Telegram | `http://localhost:8012/api/v1/oauth/callback/telegram` |
| Custom (`<slug>`) | `http://localhost:8012/api/v1/oauth/callback/<slug>` |

Use your HTTPS public origin instead of localhost for a remote installation. Custom API mounts change the callback path. Keep `FASTID_PUBLIC_URL`, provider registration and proxy configuration consistent. Enabled providers automatically appear on `/login`, `/register`, and `/settings`.

For **Google OAuth Branding Verification**, configure the following public URLs in Google Cloud Console (and set `FASTID_LEGAL_IS_DRAFT=false` with your operator name and contact email):

- **Application home page:** `{public_url}/home` (public page explaining the service without redirecting to `/login`, while `/` keeps redirecting browsers to `/login`)
- **Privacy policy link:** `{public_url}/privacy` (includes Google User Data & Limited Use disclosures)
- **Terms of service link:** `{public_url}/terms`

## Custom OAuth2 / OIDC providers

Click **Add Custom Provider** in **Admin → Settings → OAuth Providers** to connect any standards-compliant OAuth 2.0 or OpenID Connect provider:

1. **Identity & Slug**: Enter a **Display Name** (for example, `Keycloak SSO`) and a unique lowercase **Slug** (`keycloak`, 2–32 characters `a-z`, `0-9`, `-`, `_`, not colliding with built-in names). The callback URI becomes `{public_url}/api/v1/oauth/callback/<slug>`.
2. **Client Credentials**: Enter the **Client ID** and **Client Secret** (optional for public PKCE clients; leaving **Client Secret** blank when editing keeps the existing secret).
3. **Discovery or Manual Endpoints**:
   - **OIDC Discovery**: Set **Issuer URL** (e.g. `https://sso.example.com/realms/main`). FastID fetches and caches `/.well-known/openid-configuration` automatically.
   - **Manual Endpoints**: Expand **Manual OAuth2 / OIDC Endpoints** to set **Authorization URL**, **Token URL**, **Userinfo URL**, and/or **JWKS URI** directly (or override specific discovery endpoints). When **Userinfo URL** is omitted, FastID verifies the returned `id_token` against **JWKS URI**.
   - All provider URLs must use `https://` (`http://` is only permitted for `localhost` / `127.0.0.1` in local development).
4. **Scopes, PKCE & Appearance**: Configure space-separated **Scopes** (default `openid email profile`), toggle **PKCE (`S256`)**, and optionally set an **Icon URL** and **Button Color** for the sign-in button.
5. **Custom Field Mapping (Optional)**: Expand **Custom Field Mapping (Advanced)** to override how FastID extracts fields from non-standard token or userinfo JSON payloads using dot-notation paths (for example, `{"id": "user.uid", "email": "contact.email", "first_name": "profile.givenName"}`). Supported **Token Mapping** keys are `access_token`, `id_token`, `token_type`, and `expires_in`; supported **Userinfo Mapping** keys are `id`, `email`, `first_name`, `last_name`, `display_name`, and `picture`. Leave empty to use standard OIDC claim resolution.

## Telegram login

Configure Telegram OpenID Connect (Web Login) for your bot in BotFather and register `{public_url}/api/v1/oauth/callback/telegram` as the allowed redirect URI (`http://localhost:8012/api/v1/oauth/callback/telegram` locally). In **Admin → Settings → OAuth Providers → Telegram**, enter the Telegram OIDC **Client ID** and **Client Secret** and enable the provider.

FastID uses the standard OIDC Authorization Code + PKCE (`S256`) flow against `https://oauth.telegram.org` and verifies the returned `id_token` against Telegram's JWKS endpoint (`https://oauth.telegram.org/.well-known/jwks.json`).

Telegram notification delivery is configured separately with `FASTID_TELEGRAM_NOTIFICATION_ENABLED` and `FASTID_TELEGRAM_BOT_TOKEN`. Enabling Telegram login alone does not enable message delivery.

## Connected accounts

An authenticated user can connect any enabled built-in or custom provider from `/settings`, inspect linked services and disconnect them. Provider identities are visible under **Admin → Entities → OAuth Accounts**. OAuth applications consuming FastID are separate from these upstream provider registrations: configure downstream apps under **Apps**.
