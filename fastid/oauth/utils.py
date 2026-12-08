import ipaddress
from urllib.parse import urlsplit

from fastid.oauth.constants import (
    CUSTOM_PROVIDER_SLUG_RE,
    DEFAULT_CUSTOM_SCOPES,
    HEX_COLOR_RE,
    OAUTH_PROVIDER_NAMES,
)
from fastid.oauth.exceptions import OAuthProviderValidationError

LOCALHOST_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def validate_provider_slug(raw: str) -> str:
    slug = raw.strip()
    if not CUSTOM_PROVIDER_SLUG_RE.match(slug):
        msg = "Slug must be 2-32 lowercase characters (a-z, 0-9, -, _) starting with a letter or digit."
        raise OAuthProviderValidationError(msg)
    if slug in OAUTH_PROVIDER_NAMES:
        msg = f"Slug '{slug}' is reserved for a built-in provider."
        raise OAuthProviderValidationError(msg)
    return slug


def _is_unsafe_ip(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_link_local or ip.is_multicast or ip.is_unspecified or ip.is_reserved


def validate_provider_url(
    raw: str | None,
    *,
    field_label: str,
    allow_relative: bool = False,
) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if any(ch.isspace() for ch in value) or "#" in value or "\\" in value:
        msg = f"{field_label}: URL must not contain whitespace, fragments, or backslashes."
        raise OAuthProviderValidationError(msg)
    if allow_relative and value.startswith("/") and not value.startswith("//"):
        if ".." in value.split("/"):
            msg = f"{field_label}: Relative URL path must not contain '..'."
            raise OAuthProviderValidationError(msg)
        return value
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError as e:
        msg = f"{field_label}: Invalid URL."
        raise OAuthProviderValidationError(msg) from e
    scheme = parsed.scheme.lower()
    if scheme not in {"https", "http"} or not parsed.hostname:
        msg = f"{field_label}: URL must use https:// (or http:// for localhost/127.0.0.1)."
        raise OAuthProviderValidationError(msg)
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        msg = f"{field_label}: URL must not contain embedded credentials or fragments."
        raise OAuthProviderValidationError(msg)
    host = parsed.hostname.lower()
    if scheme == "http" and host not in LOCALHOST_HOSTS:
        msg = f"{field_label}: Plain http:// is only allowed for localhost or 127.0.0.1; use https://."
        raise OAuthProviderValidationError(msg)
    if _is_unsafe_ip(host):
        msg = f"{field_label}: URL host is not allowed."
        raise OAuthProviderValidationError(msg)
    return value


def validate_button_color(raw: str | None) -> str | None:
    if raw is None:
        return None
    value = raw.strip()
    if not value:
        return None
    if not HEX_COLOR_RE.match(value):
        msg = "Button color must be a valid hex color (e.g. #3b82f6)."
        raise OAuthProviderValidationError(msg)
    if len(value) == 4:  # noqa: PLR2004
        r, g, b = value[1], value[2], value[3]
        return f"#{r}{r}{g}{g}{b}{b}".lower()
    return value.lower()


def normalize_scopes(raw: str | None) -> str:
    if raw is None:
        return DEFAULT_CUSTOM_SCOPES
    seen: list[str] = []
    for part in raw.replace(",", " ").split():
        token = part.strip()
        if token and token not in seen:
            seen.append(token)
    return " ".join(seen) if seen else DEFAULT_CUSTOM_SCOPES
