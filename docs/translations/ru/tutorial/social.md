# Вход через внешние сервисы

FastID включает интеграции с **Google**, **Яндексом**, **VK** и **Telegram**. Провайдеры создаются выключенными. Зарегистрируйте приложение у провайдера, затем измените его запись в **Admin → Settings → OAuth Providers**, введите учётные данные и включите. Изменения хранятся в базе; учётные данные провайдеров не читаются из переменных окружения.

## OAuth-провайдеры

Для Google, Яндекса, VK и Telegram введите **Client ID** и **Client Secret**. Зарегистрируйте callback для фактического публичного URL FastID:

| Провайдер | Локальный callback по умолчанию |
| --- | --- |
| Google | `http://localhost:8012/api/v1/oauth/callback/google` |
| Яндекс | `http://localhost:8012/api/v1/oauth/callback/yandex` |
| VK | `http://localhost:8012/api/v1/oauth/callback/vk` |
| Telegram | `http://localhost:8012/api/v1/oauth/callback/telegram` |

Для удалённой установки замените localhost публичным HTTPS origin. Изменение пути API меняет путь callback. Согласуйте `FASTID_PUBLIC_URL`, регистрацию у провайдера и конфигурацию прокси. Включённые провайдеры появляются в интерфейсе входа.

## Вход через Telegram

Настройте Telegram OpenID Connect (Web Login) для вашего бота в BotFather и зарегистрируйте `{public_url}/api/v1/oauth/callback/telegram` в качестве разрешённого redirect URI (локально — `http://localhost:8012/api/v1/oauth/callback/telegram`). В **Admin → Settings → OAuth Providers → Telegram** укажите **Client ID** и **Client Secret** из Telegram OIDC и включите провайдера.

FastID использует стандартный поток OIDC Authorization Code + PKCE (`S256`) через `https://oauth.telegram.org` и проверяет подпись `id_token` по JWKS Telegram (`https://oauth.telegram.org/.well-known/jwks.json`).

Доставка уведомлений Telegram настраивается отдельно через `FASTID_TELEGRAM_NOTIFICATION_ENABLED` и `FASTID_TELEGRAM_BOT_TOKEN`. Включение входа через Telegram само по себе не включает доставку сообщений.

## Связанные аккаунты

Аутентифицированный пользователь может подключить провайдера на `/settings`, просмотреть связанные сервисы и отключить их. Идентичности провайдеров видны в **Admin → Entities → OAuth Accounts**. OAuth-приложения, использующие FastID, отделены от регистраций у внешних провайдеров: настраивайте клиентские приложения в **Apps**.
