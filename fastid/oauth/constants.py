import re

OAUTH_PROVIDER_NAMES: tuple[str, ...] = ("google", "telegram", "yandex", "vk")

CUSTOM_PROVIDER_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

DEFAULT_CUSTOM_SCOPES = "openid email profile"
DEFAULT_CUSTOM_BUTTON_COLOR = "#3b82f6"

AVATAR_IMPORT_TIMEOUT_SECONDS = 5.0
AVATAR_IMPORT_MAX_REDIRECTS = 3
AVATAR_REDIRECT_STATUS_CODES: frozenset[int] = frozenset({301, 302, 303, 307, 308})

ALLOWED_TOKEN_MAPPING_KEYS: frozenset[str] = frozenset(
    {"access_token", "refresh_token", "id_token", "token_type", "expires_in", "scope"}
)
ALLOWED_USERINFO_MAPPING_KEYS: frozenset[str] = frozenset(
    {
        "sub",
        "id",
        "email",
        "email_verified",
        "given_name",
        "first_name",
        "family_name",
        "last_name",
        "name",
        "display_name",
        "preferred_username",
        "username",
        "picture",
    }
)

BUILTIN_PROVIDER_PRESETS: dict[str, dict[str, object]] = {
    "google": {
        "display_name": "Google",
        "issuer_url": "https://accounts.google.com",
        "scopes": "openid email profile",
        "use_pkce": False,
        "button_color": "#F44336",
    },
    "yandex": {
        "display_name": "Yandex",
        "authorization_url": "https://oauth.yandex.ru/authorize",
        "token_url": "https://oauth.yandex.ru/token",
        "userinfo_url": "https://login.yandex.ru/info",
        "scopes": "login:email login:info login:avatar",
        "use_pkce": False,
        "button_color": "#EA4335",
    },
    "vk": {
        "display_name": "VK",
        "authorization_url": "https://id.vk.com/authorize",
        "token_url": "https://id.vk.com/oauth2/auth",
        "userinfo_url": "https://id.vk.com/oauth2/user_info",
        "scopes": "email",
        "use_pkce": True,
        "button_color": "#0077FF",
    },
    "telegram": {
        "display_name": "Telegram",
        "issuer_url": "https://oauth.telegram.org",
        "authorization_url": "https://oauth.telegram.org/auth",
        "token_url": "https://oauth.telegram.org/token",
        "jwks_uri": "https://oauth.telegram.org/.well-known/jwks.json",
        "scopes": "openid profile",
        "use_pkce": True,
        "button_color": "#03A9F4",
    },
}

BUILTIN_PROVIDER_SPECS: dict[str, dict[str, str]] = {
    "google": {
        "title": "Google",
        "protocol": "OIDC",
        "icon": "fa-google",
        "color": "#F44336",
        "description": "Sign in with Google Workspace or Gmail accounts via OpenID Connect.",
    },
    "yandex": {
        "title": "Yandex",
        "protocol": "OAuth 2.0",
        "icon": "fa-yandex",
        "color": "#EA4335",
        "description": "Sign in with Yandex ID using OAuth 2.0 authorization code flow.",
    },
    "vk": {
        "title": "VK",
        "protocol": "OAuth 2.0",
        "icon": "fa-vk",
        "color": "#0077FF",
        "description": "Sign in with VK ID using OAuth 2.0 with PKCE.",
    },
    "telegram": {
        "title": "Telegram",
        "protocol": "OIDC",
        "icon": "fa-telegram",
        "color": "#03A9F4",
        "description": "Sign in with Telegram Web Login using standard OIDC + PKCE + JWKS.",
    },
}
