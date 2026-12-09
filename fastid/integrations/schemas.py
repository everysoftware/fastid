from __future__ import annotations

from typing import Any

from pydantic import AliasChoices, Field, field_validator

from fastid.auth.schemas import OpenID, TokenResponse
from fastid.core.schemas import BaseModel
from fastid.integrations.exceptions import UserinfoError


class LoginResponse(BaseModel):
    token: TokenResponse
    token_raw: dict[str, Any]


class UserinfoResponse(BaseModel):
    userinfo: OpenID
    userinfo_raw: dict[str, Any]


class OIDCUserinfoClaims(BaseModel):
    """Pydantic parser for standard OIDC and OAuth2 userinfo/ID-token claim payloads."""

    subject: str | int | None = Field(default=None, validation_alias=AliasChoices("sub", "id", "user_id"))
    email: str | None = None
    email_verified: bool = False
    given_name: str | None = Field(default=None, validation_alias=AliasChoices("given_name", "first_name"))
    family_name: str | None = Field(default=None, validation_alias=AliasChoices("family_name", "last_name"))
    full_name: str | None = Field(default=None, validation_alias=AliasChoices("name", "display_name"))
    username: str | None = Field(default=None, validation_alias=AliasChoices("preferred_username", "username", "login"))
    picture: str | None = Field(default=None, validation_alias=AliasChoices("picture", "avatar_url", "avatar"))

    @field_validator("email", "given_name", "family_name", "full_name", "username", "picture", mode="before")
    @classmethod
    def _normalize_optional_str(cls, value: Any) -> str | None:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return None

    @field_validator("email_verified", mode="before")
    @classmethod
    def _normalize_email_verified(cls, value: Any) -> bool:
        if isinstance(value, bool):
            return value
        if value is None:
            return False
        return str(value).strip().lower() == "true"

    def to_open_id(self, *, fallback_prefix: str = "User") -> OpenID:
        if self.subject in (None, ""):
            msg = "Provider userinfo is missing subject identifier"
            raise UserinfoError(msg)
        user_id = str(self.subject)

        if self.given_name:
            first_name = self.given_name
            last_name = self.family_name
        elif self.full_name:
            parts = self.full_name.split(maxsplit=1)
            first_name = parts[0]
            last_name = self.family_name or (parts[1] if len(parts) > 1 else None)
        elif self.username:
            first_name = self.username
            last_name = self.family_name
        elif self.email:
            first_name = self.email.split("@", 1)[0]
            last_name = self.family_name
        else:
            first_name = f"{fallback_prefix} {user_id}"
            last_name = self.family_name

        display_name = (
            self.full_name
            or self.username
            or (" ".join(filter(None, (first_name, last_name))) if self.given_name else None)
        )
        return OpenID(
            id=user_id,
            email=self.email,
            email_verified=self.email_verified,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            picture=self.picture,
        )
