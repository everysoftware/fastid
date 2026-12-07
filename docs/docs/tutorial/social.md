# Social login

FastID includes integrations for **Google**, **Yandex**, **VK** and **Telegram**. Providers are seeded disabled. Register an application with the provider, then edit its record under **Admin → Settings → OAuth Providers**, enter credentials and enable it. Changes are stored in the database; provider credentials are not read from environment variables.

## OAuth providers

For Google, Yandex and VK, enter **Client ID** and **Client Secret**. Register the callback for your actual public FastID URL:

| Provider | Default local callback |
| --- | --- |
| Google | `http://localhost:8012/api/v1/oauth/callback/google` |
| Yandex | `http://localhost:8012/api/v1/oauth/callback/yandex` |
| VK | `http://localhost:8012/api/v1/oauth/callback/vk` |

Use your HTTPS public origin instead of localhost for a remote installation. Custom API mounts change the callback path. Keep `FASTID_PUBLIC_URL`, provider registration and proxy configuration consistent. The enabled providers appear in the sign-in interface.

## Telegram login

Create a bot using Telegram's BotFather and configure its domain for the FastID website. In **OAuth Providers → Telegram**, put the bot token in **Client Secret** and enable the provider. Telegram login does not use Client ID. The integration uses Telegram's login widget and the `/api/v1/oauth/callback/telegram` endpoint.

Telegram notification delivery is configured separately with `FASTID_TELEGRAM_NOTIFICATION_ENABLED` and `FASTID_TELEGRAM_BOT_TOKEN`. Enabling Telegram login alone does not enable message delivery.

## Connected accounts

An authenticated user can connect a provider from `/settings`, inspect linked services and disconnect them. Provider identities are visible under **Admin → Entities → OAuth Accounts**. OAuth applications consuming FastID are separate from these upstream provider registrations: configure downstream apps under **Apps**.
