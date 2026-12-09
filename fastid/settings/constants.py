from __future__ import annotations

from typing import Final

from fastid.auth.config import auth_settings
from fastid.core.config import Environment, branding_settings, core_settings
from fastid.email.config import email_settings
from fastid.frontend.legal import legal_settings
from fastid.integrations.config import integration_settings
from fastid.settings.schemas import SettingDefinition, SettingGroup, SettingInputType, SettingOption
from fastid.webhooks.config import webhook_settings

SETTINGS_FERNET_SALT: Final[bytes] = b"fastid-system-settings-v1"
SETTINGS_FERNET_INFO: Final[bytes] = b"fastid-system-settings-fernet"

MAX_BACKGROUND_BYTES: Final[int] = 4 * 1024 * 1024  # 4 MB
ALLOWED_BACKGROUND_CONTENT_TYPES: Final[frozenset[str]] = frozenset(
    {
        "image/png",
        "image/jpeg",
        "image/webp",
    }
)

BACKGROUND_ZONES: Final[tuple[tuple[str, str, str], ...]] = (
    (
        "auth",
        "Authentication pages",
        "Login, registration, password recovery, and OAuth consent pages.",
    ),
    (
        "account",
        "Account & profile pages",
        "User profile, security settings, 2FA, and Passkeys pages.",
    ),
    (
        "admin",
        "Admin panel",
        "SQLAdmin dashboard, entity views, and tools.",
    ),
)

BACKGROUND_TYPE_OPTIONS: Final[tuple[SettingOption, ...]] = (
    SettingOption(value="default", label="Default theme"),
    SettingOption(value="solid", label="Solid color"),
    SettingOption(value="preset", label="Built-in preset"),
    SettingOption(value="url", label="Image URL"),
    SettingOption(value="upload", label="Uploaded image"),
)

BACKGROUND_PRESET_OPTIONS: Final[tuple[SettingOption, ...]] = (
    SettingOption(value="none", label="None"),
    SettingOption(value="emerald-mist", label="Emerald Mist"),
    SettingOption(value="slate-grid", label="Slate Grid"),
    SettingOption(value="aurora-soft", label="Soft Aurora"),
    SettingOption(value="midnight-mesh", label="Midnight Mesh"),
    SettingOption(value="warm-sand", label="Warm Sand"),
    SettingOption(value="dots-minimal", label="Minimal Dots"),
)

# Each preset defines (light_css_background, dark_css_background).
BACKGROUND_PRESET_STYLES: Final[dict[str, tuple[str, str]]] = {
    "emerald-mist": (
        (
            "radial-gradient(ellipse 80% 60% at 15% 10%, rgba(33, 116, 59, 0.16), transparent 60%), "
            "radial-gradient(ellipse 70% 55% at 88% 85%, rgba(16, 185, 129, 0.12), transparent 62%), "
            "linear-gradient(180deg, #f6fbf8 0%, #eef5f0 100%)"
        ),
        (
            "radial-gradient(ellipse 80% 60% at 15% 10%, rgba(40, 148, 76, 0.24), transparent 60%), "
            "radial-gradient(ellipse 70% 55% at 88% 85%, rgba(16, 185, 129, 0.16), transparent 62%), "
            "linear-gradient(180deg, #0d1410 0%, #111915 100%)"
        ),
    ),
    "slate-grid": (
        (
            "linear-gradient(to right, rgba(32, 37, 43, 0.05) 1px, transparent 1px) 0 0 / 32px 32px, "
            "linear-gradient(to bottom, rgba(32, 37, 43, 0.05) 1px, transparent 1px) 0 0 / 32px 32px, "
            "linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%)"
        ),
        (
            "linear-gradient(to right, rgba(255, 255, 255, 0.05) 1px, transparent 1px) 0 0 / 32px 32px, "
            "linear-gradient(to bottom, rgba(255, 255, 255, 0.05) 1px, transparent 1px) 0 0 / 32px 32px, "
            "linear-gradient(180deg, #0f1318 0%, #141920 100%)"
        ),
    ),
    "aurora-soft": (
        (
            "radial-gradient(circle at 20% 20%, rgba(56, 189, 248, 0.15), transparent 50%), "
            "radial-gradient(circle at 80% 25%, rgba(52, 211, 153, 0.16), transparent 52%), "
            "radial-gradient(circle at 50% 90%, rgba(129, 140, 248, 0.12), transparent 55%), "
            "#f8fafc"
        ),
        (
            "radial-gradient(circle at 20% 20%, rgba(56, 189, 248, 0.18), transparent 50%), "
            "radial-gradient(circle at 80% 25%, rgba(52, 211, 153, 0.18), transparent 52%), "
            "radial-gradient(circle at 50% 90%, rgba(129, 140, 248, 0.16), transparent 55%), "
            "#0e1116"
        ),
    ),
    "midnight-mesh": (
        (
            "radial-gradient(at 0% 0%, rgba(30, 58, 138, 0.12) 0px, transparent 55%), "
            "radial-gradient(at 100% 0%, rgba(15, 118, 110, 0.12) 0px, transparent 55%), "
            "linear-gradient(180deg, #f3f6fb 0%, #e9eef7 100%)"
        ),
        (
            "radial-gradient(at 0% 0%, rgba(37, 99, 235, 0.24) 0px, transparent 55%), "
            "radial-gradient(at 100% 0%, rgba(20, 184, 166, 0.2) 0px, transparent 55%), "
            "linear-gradient(180deg, #0b101b 0%, #111827 100%)"
        ),
    ),
    "warm-sand": (
        (
            "radial-gradient(ellipse 75% 55% at 85% 15%, rgba(217, 119, 6, 0.11), transparent 60%), "
            "linear-gradient(180deg, #fbfaf7 0%, #f4efe6 100%)"
        ),
        (
            "radial-gradient(ellipse 75% 55% at 85% 15%, rgba(217, 119, 6, 0.16), transparent 60%), "
            "linear-gradient(180deg, #171411 0%, #1c1814 100%)"
        ),
    ),
    "dots-minimal": (
        "radial-gradient(rgba(32, 37, 43, 0.12) 1px, transparent 1px) 0 0 / 20px 20px, #f7f8fa",
        "radial-gradient(rgba(255, 255, 255, 0.1) 1px, transparent 1px) 0 0 / 20px 20px, #121519",
    ),
}

SETTING_GROUP_META: Final[tuple[tuple[SettingGroup, str, str, str], ...]] = (
    (
        SettingGroup.auth,
        "Authentication & Registration",
        "Control sign-in methods, registration stages, password policy, and default language.",
        "fa-solid fa-shield-halved",
    ),
    (
        SettingGroup.appearance,
        "Appearance & Branding",
        "Customize backgrounds across pages, accent color, branding, and legal information.",
        "fa-solid fa-palette",
    ),
    (
        SettingGroup.notifications_tokens,
        "Notifications & Tokens",
        "Configure SMTP email delivery, Telegram bot notifications, and JWT / code lifetimes.",
        "fa-solid fa-bell",
    ),
    (
        SettingGroup.webhooks,
        "Webhooks",
        "Configure outbound webhook delivery timeouts, retries, and signature tolerances.",
        "fa-solid fa-diagram-project",
    ),
)

WEBHOOK_SIGNATURE_ALGORITHM_OPTIONS: Final[tuple[SettingOption, ...]] = (
    SettingOption(value="sha256", label="HMAC-SHA256"),
    SettingOption(value="sha512", label="HMAC-SHA512"),
    SettingOption(value="sha1", label="HMAC-SHA1 (legacy)"),
)

LOCALE_OPTIONS: Final[tuple[SettingOption, ...]] = (
    SettingOption(value="en", label="English (en)"),
    SettingOption(value="ru", label="Русский (ru)"),
)


def _background_zone_definitions() -> list[SettingDefinition]:
    defs: list[SettingDefinition] = []
    for zone, zone_label, _zone_desc in BACKGROUND_ZONES:
        env_prefix = f"FASTID_APPEARANCE_{zone.upper()}_BG"
        section = f"Background: {zone_label}"
        defs.extend(
            [
                SettingDefinition(
                    key=f"appearance.{zone}_bg_type",
                    env_var=f"{env_prefix}_TYPE",
                    group=SettingGroup.appearance,
                    section=section,
                    label="Background mode",
                    description="Choose how the background is rendered for this area.",
                    input_type=SettingInputType.select,
                    default="default",
                    options=BACKGROUND_TYPE_OPTIONS,
                ),
                SettingDefinition(
                    key=f"appearance.{zone}_bg_color",
                    env_var=f"{env_prefix}_COLOR",
                    group=SettingGroup.appearance,
                    section=section,
                    label="Background color",
                    description="Hex color used when mode is set to Solid color.",
                    input_type=SettingInputType.color,
                    default="#f5f6f8",
                ),
                SettingDefinition(
                    key=f"appearance.{zone}_bg_preset",
                    env_var=f"{env_prefix}_PRESET",
                    group=SettingGroup.appearance,
                    section=section,
                    label="Background preset",
                    description="Built-in light/dark adaptive gradient or pattern.",
                    input_type=SettingInputType.select,
                    default="none",
                    options=BACKGROUND_PRESET_OPTIONS,
                ),
                SettingDefinition(
                    key=f"appearance.{zone}_bg_url",
                    env_var=f"{env_prefix}_URL",
                    group=SettingGroup.appearance,
                    section=section,
                    label="Background image URL",
                    description="HTTP(S) or relative path to an image when mode is Image URL.",
                    input_type=SettingInputType.url,
                    default="",
                    max_length=1024,
                    placeholder="https://example.com/background.webp",
                ),
            ]
        )
    return defs


SETTING_DEFINITIONS: Final[tuple[SettingDefinition, ...]] = (
    # --- Group 1: Authentication & Registration ---
    SettingDefinition(
        key="auth.allow_registration",
        env_var="FASTID_AUTH_ALLOW_REGISTRATION",
        group=SettingGroup.auth,
        section="Registration & Sign-in Stages",
        label="Allow user registration",
        description="Enable self-service account creation on /register and POST /api/v1/register.",
        input_type=SettingInputType.boolean,
        default=True,
    ),
    SettingDefinition(
        key="auth.allow_password_login",
        env_var="FASTID_AUTH_ALLOW_PASSWORD_LOGIN",
        group=SettingGroup.auth,
        section="Registration & Sign-in Stages",
        label="Allow password sign-in",
        description="Allow email + password login on /login and password grant. Disable for Passkey/OAuth-only sign-in.",
        input_type=SettingInputType.boolean,
        default=True,
    ),
    SettingDefinition(
        key="auth.allow_password_recovery",
        env_var="FASTID_AUTH_ALLOW_PASSWORD_RECOVERY",
        group=SettingGroup.auth,
        section="Registration & Sign-in Stages",
        label="Allow password recovery",
        description="Show the 'Forgot password?' link and enable the /restore flow.",
        input_type=SettingInputType.boolean,
        default=True,
    ),
    SettingDefinition(
        key="auth.allow_totp",
        env_var="FASTID_AUTH_ALLOW_TOTP",
        group=SettingGroup.auth,
        section="Registration & Sign-in Stages",
        label="Allow TOTP two-factor authentication",
        description="Allow users to configure and use TOTP authenticator apps.",
        input_type=SettingInputType.boolean,
        default=True,
    ),
    SettingDefinition(
        key="auth.allow_passkeys",
        env_var="FASTID_AUTH_ALLOW_PASSKEYS",
        group=SettingGroup.auth,
        section="Registration & Sign-in Stages",
        label="Allow Passkeys (WebAuthn)",
        description="Enable passwordless Passkey sign-in and Passkey management in user settings.",
        input_type=SettingInputType.boolean,
        default=True,
    ),
    SettingDefinition(
        key="auth.require_terms_acceptance",
        env_var="FASTID_AUTH_REQUIRE_TERMS_ACCEPTANCE",
        group=SettingGroup.auth,
        section="Registration & Sign-in Stages",
        label="Require Terms & Privacy acceptance",
        description="Show a mandatory Terms of Service and Privacy Policy checkbox during registration.",
        input_type=SettingInputType.boolean,
        default=True,
    ),
    SettingDefinition(
        key="auth.password_min_length",
        env_var="FASTID_AUTH_PASSWORD_MIN_LENGTH",
        group=SettingGroup.auth,
        section="Password Policy",
        label="Minimum password length",
        description="Minimum number of characters required when registering or changing a password.",
        input_type=SettingInputType.integer,
        default=8,
        min_value=4,
        max_value=128,
    ),
    SettingDefinition(
        key="auth.password_require_uppercase",
        env_var="FASTID_AUTH_PASSWORD_REQUIRE_UPPERCASE",
        group=SettingGroup.auth,
        section="Password Policy",
        label="Require uppercase letter",
        description="Passwords must include at least one uppercase letter (A-Z).",
        input_type=SettingInputType.boolean,
        default=False,
    ),
    SettingDefinition(
        key="auth.password_require_digit",
        env_var="FASTID_AUTH_PASSWORD_REQUIRE_DIGIT",
        group=SettingGroup.auth,
        section="Password Policy",
        label="Require digit",
        description="Passwords must include at least one numeric digit (0-9).",
        input_type=SettingInputType.boolean,
        default=False,
    ),
    SettingDefinition(
        key="auth.password_require_special",
        env_var="FASTID_AUTH_PASSWORD_REQUIRE_SPECIAL",
        group=SettingGroup.auth,
        section="Password Policy",
        label="Require special character",
        description="Passwords must include at least one non-alphanumeric symbol.",
        input_type=SettingInputType.boolean,
        default=False,
    ),
    SettingDefinition(
        key="core.default_locale",
        env_var="FASTID_DEFAULT_LOCALE",
        group=SettingGroup.auth,
        section="Localization",
        label="Default language",
        description="Fallback UI language when a visitor has no language cookie or Accept-Language match.",
        input_type=SettingInputType.select,
        default=core_settings.default_locale if core_settings.default_locale in {"en", "ru"} else "en",
        options=LOCALE_OPTIONS,
    ),
    SettingDefinition(
        key="core.public_url",
        env_var="FASTID_PUBLIC_URL",
        group=SettingGroup.auth,
        section="Server & Proxy",
        label="Public URL",
        description=(
            "Canonical external HTTP(S) base URL of this FastID instance (e.g. https://id.example.com). "
            "Used as OIDC issuer, OAuth callback base, and email links. Leave empty to infer from request headers."
        ),
        input_type=SettingInputType.url,
        default=core_settings.public_url or "",
        max_length=512,
        placeholder="https://id.example.com",
    ),
    SettingDefinition(
        key="core.behind_proxy",
        env_var="FASTID_BEHIND_PROXY",
        group=SettingGroup.auth,
        section="Server & Proxy",
        label="Trust reverse proxy headers",
        description="Use X-Forwarded-Host and X-Forwarded-Proto when Public URL is empty.",
        input_type=SettingInputType.boolean,
        default=core_settings.behind_proxy,
    ),
    SettingDefinition(
        key="security.rate_limit_enabled",
        env_var="FASTID_RATE_LIMIT_ENABLED",
        group=SettingGroup.auth,
        section="Rate Limiting & Abuse Protection",
        label="Enable rate limiting",
        description="Protect registration, login, OTP, and token endpoints against brute-force and spam.",
        input_type=SettingInputType.boolean,
        default=core_settings.env != Environment.test,
    ),
    SettingDefinition(
        key="security.rate_limit_window_seconds",
        env_var="FASTID_RATE_LIMIT_WINDOW_SECONDS",
        group=SettingGroup.auth,
        section="Rate Limiting & Abuse Protection",
        label="Rate limit window (seconds)",
        description="Time window in seconds for counting requests per IP and per account/email.",
        input_type=SettingInputType.integer,
        default=60,
        min_value=10,
        max_value=3600,
    ),
    SettingDefinition(
        key="security.rate_limit_register_max",
        env_var="FASTID_RATE_LIMIT_REGISTER_MAX",
        group=SettingGroup.auth,
        section="Rate Limiting & Abuse Protection",
        label="Max registrations per window",
        description="Maximum registration attempts per IP or email within one window.",
        input_type=SettingInputType.integer,
        default=5,
        min_value=1,
        max_value=1000,
    ),
    SettingDefinition(
        key="security.rate_limit_login_max",
        env_var="FASTID_RATE_LIMIT_LOGIN_MAX",
        group=SettingGroup.auth,
        section="Rate Limiting & Abuse Protection",
        label="Max login / MFA attempts per window",
        description="Maximum password, passkey, or MFA login attempts per IP or account within one window.",
        input_type=SettingInputType.integer,
        default=10,
        min_value=1,
        max_value=1000,
    ),
    SettingDefinition(
        key="security.rate_limit_otp_max",
        env_var="FASTID_RATE_LIMIT_OTP_MAX",
        group=SettingGroup.auth,
        section="Rate Limiting & Abuse Protection",
        label="Max OTP requests per window",
        description="Maximum OTP send or verification attempts per IP or contact within one window.",
        input_type=SettingInputType.integer,
        default=5,
        min_value=1,
        max_value=1000,
    ),
    SettingDefinition(
        key="security.rate_limit_token_max",
        env_var="FASTID_RATE_LIMIT_TOKEN_MAX",
        group=SettingGroup.auth,
        section="Rate Limiting & Abuse Protection",
        label="Max OAuth /token requests per window",
        description="Maximum OAuth2 token endpoint requests per IP within one window.",
        input_type=SettingInputType.integer,
        default=30,
        min_value=1,
        max_value=10000,
    ),
    # --- Group 2: Appearance & Branding ---
    SettingDefinition(
        key="branding.title",
        env_var="FASTID_BRANDING_TITLE",
        group=SettingGroup.appearance,
        section="Branding",
        label="Service title",
        description="Displayed in page titles, navigation header, Passkey RP name, TOTP issuer, and emails.",
        input_type=SettingInputType.string,
        default=branding_settings.title,
        max_length=120,
    ),
    SettingDefinition(
        key="branding.service_name",
        env_var="FASTID_BRANDING_SERVICE_NAME",
        group=SettingGroup.appearance,
        section="Branding",
        label="Service slug / identifier",
        description="Short machine-readable service name used for metadata and identifiers.",
        input_type=SettingInputType.string,
        default=branding_settings.service_name,
        max_length=64,
        placeholder="fastid",
    ),
    SettingDefinition(
        key="branding.notify_from",
        env_var="FASTID_BRANDING_NOTIFY_FROM",
        group=SettingGroup.appearance,
        section="Branding",
        label="Notification sender name",
        description="Sender display name for outgoing emails. Defaults to Service title when empty.",
        input_type=SettingInputType.string,
        default=branding_settings.notify_from,
        max_length=120,
        placeholder="FastID",
    ),
    SettingDefinition(
        key="branding.admin_logo_url",
        env_var="FASTID_BRANDING_ADMIN_LOGO_URL",
        group=SettingGroup.appearance,
        section="Branding",
        label="Admin logo URL",
        description="Logo URL displayed in the admin panel sidebar.",
        input_type=SettingInputType.string,
        default=branding_settings.admin_logo_url,
        max_length=512,
    ),
    SettingDefinition(
        key="branding.admin_favicon_url",
        env_var="FASTID_BRANDING_ADMIN_FAVICON_URL",
        group=SettingGroup.appearance,
        section="Branding",
        label="Admin favicon URL",
        description="Favicon URL used for admin panel browser tabs.",
        input_type=SettingInputType.string,
        default=branding_settings.admin_favicon_url,
        max_length=512,
    ),
    SettingDefinition(
        key="appearance.accent_color",
        env_var="FASTID_APPEARANCE_ACCENT_COLOR",
        group=SettingGroup.appearance,
        section="Branding",
        label="Primary accent color",
        description="Primary brand color for buttons, links, and focus rings on user pages and admin.",
        input_type=SettingInputType.color,
        default="#216b38",
    ),
    *_background_zone_definitions(),
    SettingDefinition(
        key="legal.operator_name",
        env_var="FASTID_LEGAL_OPERATOR_NAME",
        group=SettingGroup.appearance,
        section="Legal Pages (/terms & /privacy)",
        label="Operator name",
        description="Organization or individual name shown on the Terms of Service and Privacy Policy pages.",
        input_type=SettingInputType.string,
        default=legal_settings.operator_name,
        max_length=200,
    ),
    SettingDefinition(
        key="legal.contact_email",
        env_var="FASTID_LEGAL_CONTACT_EMAIL",
        group=SettingGroup.appearance,
        section="Legal Pages (/terms & /privacy)",
        label="Legal contact email",
        description="Contact email address published on /terms and /privacy.",
        input_type=SettingInputType.string,
        default=str(legal_settings.contact_email),
        max_length=254,
    ),
    SettingDefinition(
        key="legal.updated_on",
        env_var="FASTID_LEGAL_UPDATED_ON",
        group=SettingGroup.appearance,
        section="Legal Pages (/terms & /privacy)",
        label="Policy updated date",
        description="Human-readable last updated date displayed on legal pages.",
        input_type=SettingInputType.string,
        default=legal_settings.updated_on,
        max_length=64,
    ),
    SettingDefinition(
        key="legal.is_draft",
        env_var="FASTID_LEGAL_IS_DRAFT",
        group=SettingGroup.appearance,
        section="Legal Pages (/terms & /privacy)",
        label="Mark legal pages as draft",
        description="Show the draft disclaimer banner on /terms and /privacy.",
        input_type=SettingInputType.boolean,
        default=legal_settings.is_draft,
    ),
    # --- Group 3: Notifications & Tokens ---
    SettingDefinition(
        key="email.smtp_enabled",
        env_var="FASTID_SMTP_ENABLED",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="Enable SMTP email delivery",
        description="Send verification codes and notifications via SMTP.",
        input_type=SettingInputType.boolean,
        default=email_settings.smtp_enabled,
    ),
    SettingDefinition(
        key="email.smtp_ssl",
        env_var="FASTID_SMTP_SSL",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="Use SMTP over SSL/TLS",
        description="Connect using implicit TLS (SMTPS, typically port 465).",
        input_type=SettingInputType.boolean,
        default=email_settings.smtp_ssl,
    ),
    SettingDefinition(
        key="email.smtp_host",
        env_var="FASTID_SMTP_HOST",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="SMTP host",
        description="Hostname or IP address of the SMTP server.",
        input_type=SettingInputType.string,
        default=email_settings.smtp_host,
        max_length=255,
    ),
    SettingDefinition(
        key="email.smtp_port",
        env_var="FASTID_SMTP_PORT",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="SMTP port",
        description="TCP port of the SMTP server (e.g. 587, 465, or 1025).",
        input_type=SettingInputType.integer,
        default=email_settings.smtp_port,
        min_value=1,
        max_value=65535,
    ),
    SettingDefinition(
        key="email.smtp_auth",
        env_var="FASTID_SMTP_AUTH",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="Use SMTP authentication",
        description="Authenticate with username and password before sending emails.",
        input_type=SettingInputType.boolean,
        default=email_settings.smtp_auth,
    ),
    SettingDefinition(
        key="email.smtp_username",
        env_var="FASTID_SMTP_USERNAME",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="SMTP username",
        description="Login username for SMTP authentication.",
        input_type=SettingInputType.string,
        default=email_settings.smtp_username,
        max_length=255,
    ),
    SettingDefinition(
        key="email.smtp_password",
        env_var="FASTID_SMTP_PASSWORD",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="SMTP auth key",
        description="Stored encrypted at rest. Leave empty to keep the current secret.",
        input_type=SettingInputType.secret,
        default=email_settings.smtp_password,
        is_secret=True,
        max_length=512,
    ),
    SettingDefinition(
        key="email.smtp_from_email",
        env_var="FASTID_SMTP_FROM_EMAIL",
        group=SettingGroup.notifications_tokens,
        section="SMTP Email",
        label="SMTP From address",
        description="Sender email address. Defaults to SMTP username when empty.",
        input_type=SettingInputType.string,
        default=email_settings.smtp_from_email,
        max_length=254,
        placeholder="noreply@example.com",
    ),
    SettingDefinition(
        key="integrations.telegram_notification_enabled",
        env_var="FASTID_TELEGRAM_NOTIFICATION_ENABLED",
        group=SettingGroup.notifications_tokens,
        section="Telegram Notifications",
        label="Enable Telegram notifications",
        description="Send verification codes and alerts via Telegram bot.",
        input_type=SettingInputType.boolean,
        default=integration_settings.telegram_notification_enabled,
    ),
    SettingDefinition(
        key="integrations.telegram_bot_token",
        env_var="FASTID_TELEGRAM_BOT_TOKEN",
        group=SettingGroup.notifications_tokens,
        section="Telegram Notifications",
        label="Telegram bot token",
        description="BotFather API token, stored encrypted at rest. Leave empty to keep current token.",
        input_type=SettingInputType.secret,
        default=integration_settings.telegram_bot_token,
        is_secret=True,
        max_length=512,
    ),
    SettingDefinition(
        key="auth.jwt_access_expires_in",
        env_var="FASTID_JWT_ACCESS_EXPIRES_IN",
        group=SettingGroup.notifications_tokens,
        section="Tokens & Verification Codes",
        label="Access token lifetime (seconds)",
        description="TTL of issued access JWTs and session cookies (default: 3600 = 1 hour).",
        input_type=SettingInputType.integer,
        default=auth_settings.jwt_access_expires_in,
        min_value=60,
        max_value=2592000,
    ),
    SettingDefinition(
        key="auth.jwt_refresh_expires_in",
        env_var="FASTID_JWT_REFRESH_EXPIRES_IN",
        group=SettingGroup.notifications_tokens,
        section="Tokens & Verification Codes",
        label="Refresh token lifetime (seconds)",
        description="TTL of issued refresh JWTs (default: 43200 = 30 days in minutes or seconds).",
        input_type=SettingInputType.integer,
        default=auth_settings.jwt_refresh_expires_in,
        min_value=300,
        max_value=31536000,
    ),
    SettingDefinition(
        key="auth.jwt_verify_token_expires_in",
        env_var="FASTID_JWT_VERIFY_TOKEN_EXPIRES_IN",
        group=SettingGroup.notifications_tokens,
        section="Tokens & Verification Codes",
        label="Verify token lifetime (seconds)",
        description="TTL of action verification tokens (default: 300 = 5 minutes).",
        input_type=SettingInputType.integer,
        default=auth_settings.jwt_verify_token_expires_in,
        min_value=60,
        max_value=86400,
    ),
    SettingDefinition(
        key="auth.authorization_code_expires_in",
        env_var="FASTID_AUTHORIZATION_CODE_EXPIRES_IN",
        group=SettingGroup.notifications_tokens,
        section="Tokens & Verification Codes",
        label="OAuth2 authorization code TTL (seconds)",
        description="Lifetime of single-use OAuth2 authorization codes (default: 300).",
        input_type=SettingInputType.integer,
        default=auth_settings.authorization_code_expires_in,
        min_value=30,
        max_value=3600,
    ),
    SettingDefinition(
        key="auth.verification_code_expires_in",
        env_var="FASTID_VERIFICATION_CODE_EXPIRES_IN",
        group=SettingGroup.notifications_tokens,
        section="Tokens & Verification Codes",
        label="OTP verification code TTL (seconds)",
        description="Lifetime of email/Telegram OTP codes (default: 300).",
        input_type=SettingInputType.integer,
        default=auth_settings.verification_code_expires_in,
        min_value=30,
        max_value=3600,
    ),
    SettingDefinition(
        key="auth.app_expires_in_seconds",
        env_var="FASTID_APP_EXPIRES_IN_SECONDS",
        group=SettingGroup.notifications_tokens,
        section="Tokens & Verification Codes",
        label="OAuth client cache TTL (seconds)",
        description="Redis cache lifetime for OAuth application metadata snapshots (default: 60).",
        input_type=SettingInputType.integer,
        default=auth_settings.app_expires_in_seconds,
        min_value=5,
        max_value=86400,
    ),
    # --- Group 4: Webhooks ---
    SettingDefinition(
        key="webhooks.timeout_seconds",
        env_var="FASTID_WEBHOOK_TIMEOUT_SECONDS",
        group=SettingGroup.webhooks,
        section="Delivery",
        label="HTTP timeout (seconds)",
        description="Maximum time to wait for a webhook endpoint response.",
        input_type=SettingInputType.integer,
        default=10,
        min_value=1,
        max_value=120,
    ),
    SettingDefinition(
        key="webhooks.max_retries",
        env_var="FASTID_WEBHOOK_MAX_RETRIES",
        group=SettingGroup.webhooks,
        section="Delivery",
        label="Max retry attempts",
        description="Number of retry attempts after a network error or 5xx response.",
        input_type=SettingInputType.integer,
        default=1,
        min_value=0,
        max_value=5,
    ),
    SettingDefinition(
        key="webhooks.allow_insecure_urls",
        env_var="FASTID_WEBHOOK_ALLOW_INSECURE_URLS",
        group=SettingGroup.webhooks,
        section="Delivery",
        label="Allow insecure HTTP webhook URLs",
        description="Allow delivering webhooks to plain http:// endpoints (disable in production).",
        input_type=SettingInputType.boolean,
        default=False,
    ),
    SettingDefinition(
        key="webhooks.signature_algorithm",
        env_var="FASTID_WEBHOOK_SIGNATURE_ALGORITHM",
        group=SettingGroup.webhooks,
        section="Signatures & Caching",
        label="Signature algorithm",
        description="HMAC digest algorithm used to sign outgoing webhook payloads.",
        input_type=SettingInputType.select,
        default=str(webhook_settings.signature_algorithm),
        options=WEBHOOK_SIGNATURE_ALGORITHM_OPTIONS,
    ),
    SettingDefinition(
        key="webhooks.signature_header",
        env_var="FASTID_WEBHOOK_SIGNATURE_HEADER",
        group=SettingGroup.webhooks,
        section="Signatures & Caching",
        label="Signature header name",
        description="HTTP header carrying the HMAC webhook signature.",
        input_type=SettingInputType.string,
        default=webhook_settings.signature_header,
        max_length=128,
    ),
    SettingDefinition(
        key="webhooks.timestamp_header",
        env_var="FASTID_WEBHOOK_TIMESTAMP_HEADER",
        group=SettingGroup.webhooks,
        section="Signatures & Caching",
        label="Timestamp header name",
        description="HTTP header carrying the Unix timestamp of webhook delivery.",
        input_type=SettingInputType.string,
        default=webhook_settings.timestamp_header,
        max_length=128,
    ),
    SettingDefinition(
        key="webhooks.id_header",
        env_var="FASTID_WEBHOOK_ID_HEADER",
        group=SettingGroup.webhooks,
        section="Signatures & Caching",
        label="Webhook ID header name",
        description="HTTP header carrying the unique webhook delivery identifier.",
        input_type=SettingInputType.string,
        default=webhook_settings.id_header,
        max_length=128,
    ),
    SettingDefinition(
        key="webhooks.tolerance_seconds",
        env_var="FASTID_WEBHOOK_TOLERANCE_SECONDS",
        group=SettingGroup.webhooks,
        section="Signatures & Caching",
        label="Signature timestamp tolerance (seconds)",
        description="Maximum allowed clock skew when verifying webhook signatures.",
        input_type=SettingInputType.integer,
        default=webhook_settings.tolerance_seconds,
        min_value=30,
        max_value=3600,
    ),
    SettingDefinition(
        key="webhooks.page_expires_in_seconds",
        env_var="FASTID_WEBHOOK_PAGE_EXPIRES_IN_SECONDS",
        group=SettingGroup.webhooks,
        section="Signatures & Caching",
        label="Webhook list cache TTL (seconds)",
        description="Cache lifetime for paginated webhook queries.",
        input_type=SettingInputType.integer,
        default=webhook_settings.page_expires_in_seconds,
        min_value=5,
        max_value=3600,
    ),
)

SETTING_DEFINITIONS_BY_KEY: Final[dict[str, SettingDefinition]] = {
    definition.key: definition for definition in SETTING_DEFINITIONS
}
