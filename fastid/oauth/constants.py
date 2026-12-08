import re

OAUTH_PROVIDER_NAMES: tuple[str, ...] = ("google", "telegram", "yandex", "vk")

CUSTOM_PROVIDER_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")
HEX_COLOR_RE = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")

DEFAULT_CUSTOM_SCOPES = "openid email profile"
DEFAULT_CUSTOM_BUTTON_COLOR = "#3b82f6"

AVATAR_IMPORT_TIMEOUT_SECONDS = 5.0
AVATAR_IMPORT_MAX_REDIRECTS = 3
AVATAR_REDIRECT_STATUS_CODES: frozenset[int] = frozenset({301, 302, 303, 307, 308})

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
