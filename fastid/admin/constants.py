import re
from typing import Any

# User Tools constants
ALLOWED_TABS = {"register", "token", "impersonate"}
ALLOWED_SCOPES = ("openid", "email", "name", "offline_access", "admin")
ALLOWED_IMPERSONATE_TARGETS = {"/profile", "/settings", "/"}
MIN_TTL_SECONDS = 60
MAX_TTL_SECONDS = 30 * 24 * 3600

# App Tools constants
APP_TABS = {"register", "token", "rotate"}
REGISTER_FIELDS = (
    "name",
    "slug",
    "redirect_uris",
    "logo_url",
    "description",
    "homepage_url",
    "privacy_policy_url",
    "terms_of_service_url",
)

CYRILLIC_SLUG = str.maketrans(
    dict(
        zip(
            "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
            (
                "a",
                "b",
                "v",
                "g",
                "d",
                "e",
                "e",
                "zh",
                "z",
                "i",
                "y",
                "k",
                "l",
                "m",
                "n",
                "o",
                "p",
                "r",
                "s",
                "t",
                "u",
                "f",
                "kh",
                "ts",
                "ch",
                "sh",
                "shch",
                "",
                "y",
                "",
                "e",
                "yu",
                "ya",
            ),
            strict=True,
        )
    )
)

# Template Editor constants
TEMPLATE_CHANNELS = {"email", "telegram"}
TEMPLATE_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

DEFAULT_SAMPLE_CONTEXT: dict[str, Any] = {
    "code": "482916",
    "link": "https://fastid.example.com/profile",
    "user": {
        "first_name": "Dmitrii",
        "last_name": "Skripov",
        "email": "dmitrii@example.com",
        "display_name": "Dmitrii Skripov",
    },
}

DEFAULT_EMAIL_SOURCE = (
    "{% extends base %}\n\n"
    "{% block content %}\n"
    "    <p>Hello, {{ user.first_name }}!</p>\n"
    "    <p>Your verification code:</p>\n"
    '    <p style="font-size: 24px; font-weight: bold;">{{ code }}</p>\n'
    "{% endblock %}\n"
)

DEFAULT_TELEGRAM_SOURCE = "Hello, *{{ user.first_name }}*!\n\nYour verification code: `{{ code }}`"
