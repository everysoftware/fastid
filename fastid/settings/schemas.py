from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import Field

from fastid.core.schemas import BaseModel


class SettingGroup(StrEnum):
    auth = "auth"
    appearance = "appearance"
    notifications_tokens = "notifications_tokens"
    webhooks = "webhooks"


class SettingInputType(StrEnum):
    boolean = "boolean"
    integer = "integer"
    string = "string"
    secret = "secret"  # noqa: S105  # pragma: allowlist secret
    select = "select"
    color = "color"
    url = "url"


class SettingSource(StrEnum):
    env = "env"
    database = "database"
    default = "default"


class SettingOption(BaseModel):
    value: str
    label: str


class SettingDefinition(BaseModel):
    key: str
    env_var: str
    group: SettingGroup
    section: str
    label: str
    description: str
    input_type: SettingInputType
    default: Any
    is_secret: bool = False
    min_value: int | None = None
    max_value: int | None = None
    max_length: int | None = None
    options: tuple[SettingOption, ...] = ()
    placeholder: str = ""


class ResolvedSettingDTO(BaseModel):
    definition: SettingDefinition
    value: Any
    display_value: str
    source: SettingSource
    is_env_locked: bool
    is_secret_set: bool = False


class BackgroundZoneDTO(BaseModel):
    zone: str
    label: str
    description: str
    bg_type: str
    bg_color: str
    bg_preset: str
    bg_url: str
    has_upload: bool
    upload_url: str | None = None
    is_env_locked: bool = False


class AuthPolicyDTO(BaseModel):
    allow_registration: bool = True
    allow_password_login: bool = True
    allow_password_recovery: bool = True
    allow_totp: bool = True
    allow_passkeys: bool = True
    require_terms_acceptance: bool = True
    password_min_length: int = 8
    password_require_uppercase: bool = False
    password_require_digit: bool = False
    password_require_special: bool = False


class LegalContextDTO(BaseModel):
    operator_name: str
    contact_email: str
    updated_on: str
    is_draft: bool


class AppearanceContextDTO(BaseModel):
    accent_color: str
    auth_css: str
    account_css: str
    admin_css: str
    auth_has_custom_bg: bool = False
    account_has_custom_bg: bool = False
    admin_has_custom_bg: bool = False


class BackgroundAssetDTO(BaseModel):
    slug: str
    content_type: str
    data: bytes = Field(exclude=True)
    etag: str
