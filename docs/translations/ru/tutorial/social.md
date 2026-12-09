# Вход через внешние сервисы

FastID включает встроенные интеграции с **Google**, **Яндексом**, **VK** и **Telegram**, а также поддерживает **пользовательские OAuth 2.0 / OpenID Connect (OIDC) провайдеры** (например, Keycloak, Authentik, GitLab, Okta или Auth0). Встроенные провайдеры создаются выключенными. Учётные данные всех провайдеров и настройки пользовательских интеграций хранятся в базе и управляются через **Admin → Settings → OAuth Providers**; учётные данные провайдеров не читаются из переменных окружения.

## Панель OAuth Providers в админке

Откройте **Admin → Settings → OAuth Providers** (`/admin/oauth-providers`) для настройки встроенных и пользовательских провайдеров:

- **Сетка встроенных провайдеров**: карточки Google, Яндекса, VK и Telegram с фирменными иконками, бейджами протокола (`OIDC` / `OAuth 2.0`), статусами (`Active`, `Configured (Disabled)`, `Not configured`), копированием Redirect URI в один клик, быстрым переключением **Enable / Disable** и встроенной панелью **Configure** для ввода **Client ID** и **Client Secret** (если оставить **Client Secret** пустым при редактировании, текущий секрет сохраняется).
- **Раздел пользовательских провайдеров**: создание, редактирование, включение/отключение и удаление пользовательских OAuth 2.0 / OIDC провайдеров с автоматическим OIDC Discovery или ручными эндпоинтами.

Зарегистрируйте callback URI для фактического публичного URL FastID:

| Провайдер | Локальный callback по умолчанию |
| --- | --- |
| Google | `http://localhost:8012/api/v1/oauth/callback/google` |
| Яндекс | `http://localhost:8012/api/v1/oauth/callback/yandex` |
| VK | `http://localhost:8012/api/v1/oauth/callback/vk` |
| Telegram | `http://localhost:8012/api/v1/oauth/callback/telegram` |
| Пользовательский (`<slug>`) | `http://localhost:8012/api/v1/oauth/callback/<slug>` |

Для удалённой установки замените localhost публичным HTTPS origin. Изменение пути API меняет путь callback. Согласуйте `FASTID_PUBLIC_URL`, регистрацию у провайдера и конфигурацию прокси. Включённые провайдеры автоматически появляются на `/login`, `/register` и `/settings`.

Для прохождения **Google OAuth Branding Verification** укажите в Google Cloud Console следующие публичные URL (а также задайте `FASTID_LEGAL_IS_DRAFT=false`, реальное имя оператора и контактный email):

- **Application home page:** `{public_url}/home` (публичная страница с описанием сервиса без редиректа на `/login`, при этом `/` сохраняет редирект на `/login`)
- **Privacy policy link:** `{public_url}/privacy` (содержит раздел о данных Google и Google API Services User Data Policy / Limited Use)
- **Terms of service link:** `{public_url}/terms`

## Пользовательские OAuth2 / OIDC провайдеры

Нажмите **Add Custom Provider** в **Admin → Settings → OAuth Providers**, чтобы подключить любой совместимый OAuth 2.0 или OpenID Connect провайдер:

1. **Имя и Slug**: укажите **Display Name** (например, `Keycloak SSO`) и уникальный **Slug** в нижнем регистре (`keycloak`, от 2 до 32 символов `a-z`, `0-9`, `-`, `_`, не пересекающийся со встроенными именами). Callback URI будет иметь вид `{public_url}/api/v1/oauth/callback/<slug>`.
2. **Учётные данные клиента**: введите **Client ID** и **Client Secret** (необязательно для публичных PKCE-клиентов; при редактировании пустое поле **Client Secret** сохраняет текущий секрет).
3. **Discovery или ручные эндпоинты**:
   - **OIDC Discovery**: укажите **Issuer URL** (например, `https://sso.example.com/realms/main`). FastID автоматически загрузит и закэширует `/.well-known/openid-configuration`.
   - **Ручные эндпоинты**: раскройте **Manual OAuth2 / OIDC Endpoints**, чтобы явно задать **Authorization URL**, **Token URL**, **Userinfo URL** и/или **JWKS URI** (или переопределить отдельные адреса discovery). Если **Userinfo URL** не задан, FastID проверяет подпись `id_token` через **JWKS URI**.
   - Все URL провайдера обязаны использовать `https://` (`http://` разрешён только для `localhost` / `127.0.0.1` при локальной разработке).
4. **Scopes, PKCE и внешний вид**: задайте **Scopes** через пробел (по умолчанию `openid email profile`), включите **PKCE (`S256`)** и при желании укажите **Icon URL** и **Button Color** для кнопки входа.
5. **Пользовательский маппинг полей (необязательно)**: раскройте **Custom Field Mapping (Advanced)**, чтобы переопределить извлечение полей из нестандартных JSON-ответов токенов или userinfo через пути с точками (например, `{"id": "user.uid", "email": "contact.email", "first_name": "profile.givenName"}`). Поддерживаемые ключи **Token Mapping**: `access_token`, `id_token`, `token_type`, `expires_in`; поддерживаемые ключи **Userinfo Mapping**: `id`, `email`, `first_name`, `last_name`, `display_name`, `picture`. Оставьте пустым для стандартного разбора OIDC claims.

## Вход через Telegram

Настройте Telegram OpenID Connect (Web Login) для вашего бота в BotFather и зарегистрируйте `{public_url}/api/v1/oauth/callback/telegram` в качестве разрешённого redirect URI (локально — `http://localhost:8012/api/v1/oauth/callback/telegram`). В **Admin → Settings → OAuth Providers → Telegram** укажите **Client ID** и **Client Secret** из Telegram OIDC и включите провайдера.

FastID использует стандартный поток OIDC Authorization Code + PKCE (`S256`) через `https://oauth.telegram.org` и проверяет подпись `id_token` по JWKS Telegram (`https://oauth.telegram.org/.well-known/jwks.json`).

Доставка уведомлений Telegram настраивается отдельно через `FASTID_TELEGRAM_NOTIFICATION_ENABLED` и `FASTID_TELEGRAM_BOT_TOKEN`. Включение входа через Telegram само по себе не включает доставку сообщений.

## Связанные аккаунты

Аутентифицированный пользователь может подключить любого включённого встроенного или пользовательского провайдера на `/settings`, просмотреть связанные сервисы и отключить их. Идентичности провайдеров видны в **Admin → Entities → OAuth Accounts**. OAuth-приложения, использующие FastID, отделены от регистраций у внешних провайдеров: настраивайте клиентские приложения в **Apps**.
