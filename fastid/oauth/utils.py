import ipaddress
import json
from typing import TYPE_CHECKING
from urllib.parse import urlsplit, urlunsplit

from fastid.oauth.constants import (
    ALLOWED_TOKEN_MAPPING_KEYS,
    ALLOWED_USERINFO_MAPPING_KEYS,
    CUSTOM_PROVIDER_SLUG_RE,
    DEFAULT_CUSTOM_BUTTON_COLOR,
    DEFAULT_CUSTOM_SCOPES,
    HEX_COLOR_RE,
    OAUTH_PROVIDER_NAMES,
)
from fastid.oauth.exceptions import OAuthProviderValidationError
from fastid.oauth.schemas import (
    CustomOAuthProviderPayload,
    OAuthProviderDTO,
    ValidatedCustomProviderFields,
)

if TYPE_CHECKING:
    from fastid.oauth.models import OAuthProvider

LOCALHOST_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
_DISALLOWED_AVATAR_HOST_SUFFIXES = (".localhost", ".local", ".internal")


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


def is_public_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    """Return True only if the IP address is globally routable (not private, loopback, link-local, or reserved)."""
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        return is_public_ip(mapped)
    return ip.is_global and not (
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified
    )


def validate_avatar_url(raw: str | None) -> str:
    """Validate an external OAuth avatar URL for safe HTTPS fetching without SSRF."""
    if raw is None:
        msg = "Avatar URL is missing."
        raise ValueError(msg)
    value = raw.strip()
    if not value:
        msg = "Avatar URL is empty."
        raise ValueError(msg)
    if any(ch.isspace() for ch in value) or "#" in value or "\\" in value:
        msg = "Avatar URL must not contain whitespace, fragments, or backslashes."
        raise ValueError(msg)
    try:
        parsed = urlsplit(value)
        _ = parsed.port
    except ValueError as exc:
        msg = "Invalid avatar URL."
        raise ValueError(msg) from exc
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        msg = "Avatar URL must use https:// with a valid host."
        raise ValueError(msg)
    if parsed.username is not None or parsed.password is not None or parsed.fragment:
        msg = "Avatar URL must not contain embedded credentials or fragments."
        raise ValueError(msg)

    host = parsed.hostname.rstrip(".").lower()
    if not host or "%" in host or host == "localhost" or host.endswith(_DISALLOWED_AVATAR_HOST_SUFFIXES):
        msg = "Avatar URL host is not allowed."
        raise ValueError(msg)

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if "." not in host:
            msg = "Avatar URL host must be a fully qualified domain name or public IP."
            raise ValueError(msg) from None
    else:
        if not is_public_ip(ip):
            msg = "Avatar URL IP address is not publicly routable."
            raise ValueError(msg)

    return value


def redact_url_for_log(raw: str) -> str:
    """Strip query parameters and fragments from a URL before logging."""
    try:
        parsed = urlsplit(raw.strip())
    except ValueError:
        return "<invalid-url>"
    if not parsed.scheme or not parsed.netloc:
        return "<invalid-url>"
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, "", ""))


def provider_to_dto(provider: "OAuthProvider") -> OAuthProviderDTO:
    """Convert an OAuthProvider ORM model into an OAuthProviderDTO."""
    return OAuthProviderDTO(
        id=provider.id,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
        name=provider.name,
        enabled=provider.enabled,
        client_id=provider.client_id,
        has_secret=bool(provider.client_secret),
        display_name=provider.display_name,
        is_custom=provider.is_custom,
        issuer_url=provider.issuer_url,
        authorization_url=provider.authorization_url,
        token_url=provider.token_url,
        userinfo_url=provider.userinfo_url,
        jwks_uri=provider.jwks_uri,
        scopes=provider.scopes,
        use_pkce=provider.use_pkce,
        icon_url=provider.icon_url,
        button_color=provider.button_color,
        token_mapping=provider.token_mapping,
        userinfo_mapping=provider.userinfo_mapping,
    )


def validate_field_mapping(
    raw: dict[str, str] | None,
    *,
    allowed_keys: frozenset[str],
    field_label: str,
) -> dict[str, str] | None:
    if not raw:
        return None
    cleaned: dict[str, str] = {}
    for target, source in raw.items():
        key = str(target).strip()
        path = str(source).strip()
        if not key or not path:
            continue
        if key not in allowed_keys:
            msg = f"{field_label}: unsupported target field '{key}'."
            raise OAuthProviderValidationError(msg)
        cleaned[key] = path
    return cleaned or None


def parse_mapping_json(raw: str | None, *, field_label: str) -> dict[str, str] | None:
    text = (raw or "").strip()
    if not text:
        return None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as e:
        msg = f'{field_label}: must be a valid JSON object (e.g. {{"email": "user.email"}}).'
        raise OAuthProviderValidationError(msg) from e
    if not isinstance(parsed, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()):
        msg = f"{field_label}: must be a JSON object mapping string keys to dot-path strings."
        raise OAuthProviderValidationError(msg)
    return parsed


def validate_custom_provider_fields(data: CustomOAuthProviderPayload) -> ValidatedCustomProviderFields:
    """Validate and normalize fields for creating or updating a custom OAuth provider."""
    display_name = data.display_name.strip()
    if not display_name:
        msg = "Display Name is required."
        raise OAuthProviderValidationError(msg)
    client_id = data.client_id.strip()
    if not client_id:
        msg = "Client ID is required."
        raise OAuthProviderValidationError(msg)

    issuer_url = validate_provider_url(data.issuer_url, field_label="Issuer URL")
    authorization_url = validate_provider_url(data.authorization_url, field_label="Authorization URL")
    token_url = validate_provider_url(data.token_url, field_label="Token URL")
    userinfo_url = validate_provider_url(data.userinfo_url, field_label="Userinfo URL")
    jwks_uri = validate_provider_url(data.jwks_uri, field_label="JWKS URI")

    if not issuer_url and (not authorization_url or not token_url):
        msg = "Provide either an Issuer URL (OIDC discovery) or both Authorization URL and Token URL."
        raise OAuthProviderValidationError(msg)
    if not issuer_url and not userinfo_url and not jwks_uri:
        msg = "Provide a Userinfo URL or JWKS URI when Issuer URL is not set."
        raise OAuthProviderValidationError(msg)

    icon_url = validate_provider_url(data.icon_url, field_label="Icon URL", allow_relative=True)
    button_color = validate_button_color(data.button_color) or DEFAULT_CUSTOM_BUTTON_COLOR
    scopes = normalize_scopes(data.scopes)
    token_mapping = validate_field_mapping(
        data.token_mapping,
        allowed_keys=ALLOWED_TOKEN_MAPPING_KEYS,
        field_label="Token mapping",
    )
    userinfo_mapping = validate_field_mapping(
        data.userinfo_mapping,
        allowed_keys=ALLOWED_USERINFO_MAPPING_KEYS,
        field_label="Userinfo mapping",
    )

    return ValidatedCustomProviderFields(
        display_name=display_name,
        client_id=client_id,
        issuer_url=issuer_url,
        authorization_url=authorization_url,
        token_url=token_url,
        userinfo_url=userinfo_url,
        jwks_uri=jwks_uri,
        scopes=scopes,
        icon_url=icon_url,
        button_color=button_color,
        token_mapping=token_mapping,
        userinfo_mapping=userinfo_mapping,
    )
