from __future__ import annotations

import base64
import json
import os
import re
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

if TYPE_CHECKING:
    from collections.abc import Mapping

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from fastid.auth.config import auth_settings
from fastid.settings.constants import (
    BACKGROUND_PRESET_STYLES,
    MAX_BACKGROUND_BYTES,
    SETTING_DEFINITIONS,
    SETTING_DEFINITIONS_BY_KEY,
    SETTINGS_FERNET_INFO,
    SETTINGS_FERNET_SALT,
)
from fastid.settings.exceptions import BackgroundUploadError, PasswordPolicyError, SettingValidationError
from fastid.settings.schemas import (
    AppearanceContextDTO,
    AuthPolicyDTO,
    LegalContextDTO,
    SettingDefinition,
    SettingGroup,
    SettingInputType,
    SettingSource,
)

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off", ""})
DEFAULT_ACCENT_COLOR = "#216b38"
WEBP_HEADER_MIN_LEN = 12


def _derive_settings_fernet() -> Fernet:
    key_material = auth_settings.jwt_key.read_text(encoding="utf-8").strip().encode("utf-8")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=SETTINGS_FERNET_SALT,
        info=SETTINGS_FERNET_INFO,
    )
    return Fernet(base64.urlsafe_b64encode(hkdf.derive(key_material)))


def encrypt_setting_value(plaintext: str) -> str:
    return _derive_settings_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_setting_value(ciphertext: str) -> str:
    try:
        return _derive_settings_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return ""


def compute_asset_etag(data: bytes) -> str:
    digest = hashes.Hash(hashes.SHA256())
    digest.update(data)
    return digest.finalize().hex()[:16]


def validate_background_image(data: bytes) -> tuple[str, str]:
    if not data:
        msg = "Background image file is empty"
        raise BackgroundUploadError(msg)
    if len(data) > MAX_BACKGROUND_BYTES:
        msg = "Background image exceeds the 4 MB size limit"
        raise BackgroundUploadError(msg)

    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        content_type = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        content_type = "image/jpeg"
    elif len(data) >= WEBP_HEADER_MIN_LEN and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        content_type = "image/webp"
    else:
        msg = "Unsupported image format. Please upload PNG, JPEG, or WebP."
        raise BackgroundUploadError(msg)

    return content_type, compute_asset_etag(data)


def get_env_raw_value(env_var: str) -> str | None:
    if env_var in os.environ:
        return os.environ[env_var]
    lower = env_var.lower()
    if lower in os.environ:
        return os.environ[lower]
    return None


def is_env_overridden(env_var: str) -> bool:
    return get_env_raw_value(env_var) is not None


def _validate_url_value(raw: str, label: str) -> str:
    value = raw.strip()
    if not value:
        return ""
    if any(ch in value for ch in ('"', "'", "(", ")", "\r", "\n", ";")):
        msg = f"{label}: URL contains disallowed characters"
        raise SettingValidationError(msg)
    if value.startswith("/"):
        return value
    parsed = urlsplit(value)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        msg = f"{label}: URL must start with http://, https://, or /"
        raise SettingValidationError(msg)
    return value


def _coerce_boolean(raw: Any, label: str) -> bool:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, int):
        return bool(raw)
    text = str(raw).strip().lower()
    if text in TRUE_VALUES:
        return True
    if text in FALSE_VALUES:
        return False
    msg = f"{label}: expected a boolean value"
    raise SettingValidationError(msg)


def _coerce_integer(definition: SettingDefinition, raw: Any) -> int:
    try:
        num = int(str(raw).strip())
    except (TypeError, ValueError) as exc:
        msg = f"{definition.label}: expected an integer value"
        raise SettingValidationError(msg) from exc
    if definition.min_value is not None and num < definition.min_value:
        msg = f"{definition.label}: must be at least {definition.min_value}"
        raise SettingValidationError(msg)
    if definition.max_value is not None and num > definition.max_value:
        msg = f"{definition.label}: must be at most {definition.max_value}"
        raise SettingValidationError(msg)
    return num


def _coerce_text_value(definition: SettingDefinition, text: str) -> str:
    if definition.input_type == SettingInputType.select:
        valid = {opt.value for opt in definition.options}
        if text not in valid:
            msg = f"{definition.label}: unsupported option '{text}'"
            raise SettingValidationError(msg)
        return text

    if definition.input_type == SettingInputType.color:
        if not text:
            return str(definition.default)
        if not HEX_COLOR_RE.match(text):
            msg = f"{definition.label}: expected a hex color like #216b38"
            raise SettingValidationError(msg)
        return text.lower()

    if definition.max_length is not None and len(text) > definition.max_length:
        msg = f"{definition.label}: exceeds maximum length of {definition.max_length}"
        raise SettingValidationError(msg)
    if definition.input_type == SettingInputType.url:
        return _validate_url_value(text, definition.label)
    return text


def coerce_setting_value(definition: SettingDefinition, raw: Any) -> Any:
    if definition.input_type == SettingInputType.boolean:
        return _coerce_boolean(raw, definition.label)
    if definition.input_type == SettingInputType.integer:
        return _coerce_integer(definition, raw)
    text = "" if raw is None else str(raw).strip()
    return _coerce_text_value(definition, text)


def serialize_setting_value(definition: SettingDefinition, value: Any) -> str:
    if definition.is_secret:
        return encrypt_setting_value(str(value))
    return json.dumps(value)


def deserialize_setting_value(definition: SettingDefinition, stored: str | None) -> Any:
    if stored is None:
        return definition.default
    if definition.is_secret:
        return decrypt_setting_value(stored)
    try:
        parsed = json.loads(stored)
    except json.JSONDecodeError:
        parsed = stored
    try:
        return coerce_setting_value(definition, parsed)
    except SettingValidationError:
        return definition.default


def collect_group_setting_updates(group: SettingGroup, submitted: Mapping[str, Any]) -> list[tuple[str, Any, bool]]:
    """Filter, validate, and coerce submitted settings for a setting group."""
    validated: list[tuple[str, Any, bool]] = []
    for definition in SETTING_DEFINITIONS:
        if definition.group != group or is_env_overridden(definition.env_var):
            continue
        if definition.key not in submitted:
            continue
        raw_value = submitted[definition.key]
        if definition.is_secret and (raw_value is None or str(raw_value).strip() == ""):
            # Empty secret input preserves the existing secret value.
            continue
        coerced = coerce_setting_value(definition, raw_value)
        validated.append((definition.key, coerced, definition.is_secret))
    return validated


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    cleaned = hex_color.lstrip("#")
    return (int(cleaned[0:2], 16), int(cleaned[2:4], 16), int(cleaned[4:6], 16))


def _darken_hex(hex_color: str, factor: float = 0.84) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    return f"#{int(r * factor):02x}{int(g * factor):02x}{int(b * factor):02x}"


def _lighten_hex(hex_color: str, factor: float = 0.45) -> str:
    r, g, b = _hex_to_rgb(hex_color)
    lr = int(r + (255 - r) * factor)
    lg = int(g + (255 - g) * factor)
    lb = int(b + (255 - b) * factor)
    return f"#{lr:02x}{lg:02x}{lb:02x}"


def _build_zone_css(store: RuntimeSettingsStore, zone: str) -> tuple[str, bool]:
    bg_type = store.get_str(f"appearance.{zone}_bg_type")
    if bg_type == "default":
        return "", False

    bg_color = store.get_str(f"appearance.{zone}_bg_color")
    bg_preset = store.get_str(f"appearance.{zone}_bg_preset")
    bg_url = store.get_str(f"appearance.{zone}_bg_url")
    upload_url = store.get_background_asset_url(zone)

    is_admin = zone == "admin"
    light_selector = "body.fastid-admin" if is_admin else f"body.zone-{zone}"
    dark_selector = (
        'html[data-bs-theme="dark"] body.fastid-admin' if is_admin else f'html[data-mdb-theme="dark"] body.zone-{zone}'
    )

    if bg_type == "solid" and HEX_COLOR_RE.match(bg_color):
        rule = f"{light_selector} {{ background: {bg_color}; }}"
        if is_admin:
            rule += f" :root {{ --fa-bg: {bg_color}; }}"
        return rule, True

    if bg_type == "preset" and bg_preset in BACKGROUND_PRESET_STYLES:
        light_bg, dark_bg = BACKGROUND_PRESET_STYLES[bg_preset]
        css = (
            f"{light_selector} {{ background: {light_bg}; background-attachment: fixed; }}\n"
            f"{dark_selector} {{ background: {dark_bg}; background-attachment: fixed; }}"
        )
        if is_admin:
            css += (
                f"\n@media (prefers-color-scheme: dark) {{ {light_selector} {{"
                f" background: {dark_bg}; background-attachment: fixed; }} }}"
            )
        return css, True

    image_src = ""
    if bg_type == "url" and bg_url:
        image_src = bg_url
    elif bg_type == "upload" and upload_url:
        image_src = upload_url

    if image_src:
        css = (
            f'{light_selector} {{ background-image: url("{image_src}"); '
            "background-size: cover; background-position: center; background-repeat: no-repeat; "
            "background-attachment: fixed; }"
        )
        return css, True

    return "", False


def validate_password_policy(password: str, policy: AuthPolicyDTO) -> None:
    if len(password) < policy.password_min_length:
        msg = f"Password must be at least {policy.password_min_length} characters long"
        raise PasswordPolicyError(msg)
    if policy.password_require_uppercase and not any(ch.isupper() for ch in password):
        msg = "Password must contain at least one uppercase letter"
        raise PasswordPolicyError(msg)
    if policy.password_require_digit and not any(ch.isdigit() for ch in password):
        msg = "Password must contain at least one digit"
        raise PasswordPolicyError(msg)
    if policy.password_require_special and not any(not ch.isalnum() for ch in password):
        msg = "Password must contain at least one special character"
        raise PasswordPolicyError(msg)


class RuntimeSettingsStore:
    """In-process snapshot of DB-backed settings with strict ENV > DB > Default priority."""

    def __init__(self) -> None:
        self._db_values: dict[str, Any] = {}
        self._asset_etags: dict[str, str] = {}

    def load_snapshot(self, db_values: dict[str, Any], asset_etags: dict[str, str]) -> None:
        self._db_values = dict(db_values)
        self._asset_etags = dict(asset_etags)

    def reset(self) -> None:
        self._db_values.clear()
        self._asset_etags.clear()

    def set_db_value(self, key: str, value: Any) -> None:
        self._db_values[key] = value

    def remove_db_value(self, key: str) -> None:
        self._db_values.pop(key, None)

    def set_asset_etag(self, slug: str, etag: str) -> None:
        self._asset_etags[slug] = etag

    def remove_asset_etag(self, slug: str) -> None:
        self._asset_etags.pop(slug, None)

    def get_asset_etag(self, slug: str) -> str | None:
        return self._asset_etags.get(slug)

    def get_background_asset_url(self, zone: str) -> str | None:
        slug = f"{zone}_background"
        etag = self._asset_etags.get(slug)
        if not etag:
            return None
        return f"/assets/backgrounds/{slug}?v={etag}"

    def resolve(self, key: str) -> tuple[Any, SettingSource]:
        definition = SETTING_DEFINITIONS_BY_KEY[key]
        raw_env = get_env_raw_value(definition.env_var)
        if raw_env is not None:
            try:
                return coerce_setting_value(definition, raw_env), SettingSource.env
            except SettingValidationError:
                return definition.default, SettingSource.env
        if key in self._db_values:
            return self._db_values[key], SettingSource.database
        return definition.default, SettingSource.default

    def get(self, key: str) -> Any:
        value, _ = self.resolve(key)
        return value

    def get_bool(self, key: str) -> bool:
        return bool(self.get(key))

    def get_int(self, key: str) -> int:
        return int(self.get(key))

    def get_str(self, key: str) -> str:
        return str(self.get(key))

    def get_branding_title(self) -> str:
        return self.get_str("branding.title") or "FastID"

    def get_notify_from(self) -> str:
        return self.get_str("branding.notify_from") or self.get_branding_title()

    def get_default_locale(self) -> str:
        locale = self.get_str("core.default_locale")
        return locale if locale in {"en", "ru"} else "en"

    def get_smtp_from_email(self) -> str:
        return self.get_str("email.smtp_from_email") or self.get_str("email.smtp_username")

    def get_smtp_from(self) -> str:
        return f"{self.get_notify_from()} <{self.get_smtp_from_email()}>"

    def is_smtp_enabled(self) -> bool:
        """Return whether SMTP delivery is enabled and has a configured host."""
        return self.get_bool("email.smtp_enabled") and bool(self.get_str("email.smtp_host").strip())

    def get_auth_policy(self) -> AuthPolicyDTO:
        return AuthPolicyDTO(
            allow_registration=self.get_bool("auth.allow_registration"),
            allow_password_login=self.get_bool("auth.allow_password_login"),
            allow_password_recovery=self.get_bool("auth.allow_password_recovery"),
            allow_totp=self.get_bool("auth.allow_totp"),
            allow_passkeys=self.get_bool("auth.allow_passkeys"),
            require_terms_acceptance=self.get_bool("auth.require_terms_acceptance"),
            password_min_length=self.get_int("auth.password_min_length"),
            password_require_uppercase=self.get_bool("auth.password_require_uppercase"),
            password_require_digit=self.get_bool("auth.password_require_digit"),
            password_require_special=self.get_bool("auth.password_require_special"),
        )

    def get_legal_context(self) -> LegalContextDTO:
        return LegalContextDTO(
            operator_name=self.get_str("legal.operator_name"),
            contact_email=self.get_str("legal.contact_email"),
            updated_on=self.get_str("legal.updated_on"),
            is_draft=self.get_bool("legal.is_draft"),
        )

    def get_appearance_context(self) -> AppearanceContextDTO:
        accent = self.get_str("appearance.accent_color") or DEFAULT_ACCENT_COLOR
        accent_css_frontend = ""
        accent_css_admin = ""
        if accent.lower() != DEFAULT_ACCENT_COLOR and HEX_COLOR_RE.match(accent):
            r, g, b = _hex_to_rgb(accent)
            dark_hover = _darken_hex(accent)
            dark_accent = _lighten_hex(accent, 0.42)
            dark_accent_hover = _lighten_hex(accent, 0.56)
            accent_css_frontend = (
                f":root {{ --fid-accent: {accent}; --fid-hover: {dark_hover}; "
                f"--fid-button: {accent}; --fid-button-hover: {dark_hover}; "
                f"--mdb-primary: {accent}; --mdb-primary-rgb: {r}, {g}, {b}; }}\n"
                f'html[data-mdb-theme="dark"] {{ --fid-accent: {dark_accent}; '
                f"--fid-hover: {dark_accent_hover}; --fid-button: {accent}; "
                f"--fid-button-hover: {dark_hover}; --mdb-primary-rgb: {r}, {g}, {b}; }}"
            )
            accent_css_admin = (
                f":root {{ --fa-accent: {accent}; --fa-accent-hover: {dark_hover}; "
                f"--fa-accent-text: {dark_hover}; --fa-accent-soft: rgba({r}, {g}, {b}, 0.1); "
                f"--fa-accent-border: rgba({r}, {g}, {b}, 0.28); "
                f"--tblr-primary: {accent}; --tblr-primary-rgb: {r}, {g}, {b}; }}\n"
                f'@media (prefers-color-scheme: dark) {{ :root, [data-bs-theme="dark"] {{ '
                f"--fa-accent: {accent}; --fa-accent-hover: {dark_hover}; "
                f"--fa-accent-text: {dark_accent}; --fa-accent-soft: rgba({r}, {g}, {b}, 0.16); "
                f"--fa-accent-border: rgba({r}, {g}, {b}, 0.34); "
                f"--tblr-primary: {accent}; --tblr-primary-rgb: {r}, {g}, {b}; }} }}"
            )

        auth_bg_css, auth_custom = _build_zone_css(self, "auth")
        account_bg_css, account_custom = _build_zone_css(self, "account")
        admin_bg_css, admin_custom = _build_zone_css(self, "admin")

        return AppearanceContextDTO(
            accent_color=accent,
            auth_css="\n".join(part for part in (accent_css_frontend, auth_bg_css) if part),
            account_css="\n".join(part for part in (accent_css_frontend, account_bg_css) if part),
            admin_css="\n".join(part for part in (accent_css_admin, admin_bg_css) if part),
            auth_has_custom_bg=auth_custom,
            account_has_custom_bg=account_custom,
            admin_has_custom_bg=admin_custom,
        )


runtime_settings = RuntimeSettingsStore()
