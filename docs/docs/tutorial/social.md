# Social login

FastID includes integrations for **Google**, **Yandex**, **VK** and **Telegram**. Providers are seeded disabled. Register an application with the provider, then edit its record under **Admin → Settings → OAuth Providers**, enter credentials and enable it. Changes are stored in the database; provider credentials are not read from environment variables.

## OAuth providers

For Google, Yandex, VK and Telegram, enter **Client ID** and **Client Secret**. Register the callback for your actual public FastID URL:

| Provider | Default local callback |
| --- | --- |
| Google | `http://localhost:8012/api/v1/oauth/callback/google` |
| Yandex | `http://localhost:8012/api/v1/oauth/callback/yandex` |
| VK | `http://localhost:8012/api/v1/oauth/callback/vk` |
| Telegram | `http://localhost:8012/api/v1/oauth/callback/telegram` |

Use your HTTPS public origin instead of localhost for a remote installation. Custom API mounts change the callback path. Keep `FASTID_PUBLIC_URL`, provider registration and proxy configuration consistent. The enabled providers appear in the sign-in interface.

## Telegram login

Configure Telegram OpenID Connect (Web Login) for your bot in BotFather and register `{public_url}/api/v1/oauth/callback/telegram` as the allowed redirect URI (`http://localhost:8012/api/v1/oauth/callback/telegram` locally). In **Admin → Settings → OAuth Providers → Telegram**, enter the Telegram OIDC **Client ID** and **Client Secret** and enable the provider.

FastID uses the standard OIDC Authorization Code + PKCE (`S256`) flow against `https://oauth.telegram.org` and verifies the returned `id_token` against Telegram's JWKS endpoint (`https://oauth.telegram.org/.well-known/jwks.json`).

Telegram notification delivery is configured separately with `FASTID_TELEGRAM_NOTIFICATION_ENABLED` and `FASTID_TELEGRAM_BOT_TOKEN`. Enabling Telegram login alone does not enable message delivery.

## Connected accounts

An authenticated user can connect a provider from `/settings`, inspect linked services and disconnect them. Provider identities are visible under **Admin → Entities → OAuth Accounts**. OAuth applications consuming FastID are separate from these upstream provider registrations: configure downstream apps under **Apps**.
