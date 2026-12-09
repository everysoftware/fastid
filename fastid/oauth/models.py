from __future__ import annotations

from typing import TYPE_CHECKING, Self
from uuid import UUID  # noqa: TCH003

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from fastid.database.base import VersionedEntity
from fastid.oauth.constants import OAUTH_PROVIDER_NAMES

__all__ = ["OAUTH_PROVIDER_NAMES", "OAuthAccount", "OAuthProvider"]

if TYPE_CHECKING:
    from fastid.auth.models import User
    from fastid.database.utils import EntityID
    from fastid.oauth.schemas import OpenIDBearer


class OAuthAccount(VersionedEntity):
    __tablename__ = "oauth_accounts"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    provider: Mapped[str]
    account_id: Mapped[str]
    access_token: Mapped[str | None]
    expires_in: Mapped[int | None]
    scope: Mapped[str | None]
    id_token: Mapped[str | None]
    refresh_token: Mapped[str | None]

    # Personal data
    email: Mapped[str | None] = mapped_column(index=True)
    first_name: Mapped[str | None]
    last_name: Mapped[str | None]
    display_name: Mapped[str | None]
    picture: Mapped[str | None]

    user: Mapped[User] = relationship(back_populates="oauth_accounts")

    @classmethod
    def from_open_id(cls, open_id: OpenIDBearer, user_id: EntityID) -> Self:
        from fastid.database.utils import parse_id

        return cls(
            **open_id.model_dump(exclude={"id", "id_token", "token_type", "token_id", "email_verified"}),
            account_id=open_id.id,
            user_id=parse_id(user_id),
        )


class OAuthProvider(VersionedEntity):
    __tablename__ = "oauth_providers"

    name: Mapped[str] = mapped_column(unique=True)
    enabled: Mapped[bool] = mapped_column(default=False)
    client_id: Mapped[str] = mapped_column(default="")
    client_secret: Mapped[str] = mapped_column(default="")
    display_name: Mapped[str | None] = mapped_column(default=None)
    is_custom: Mapped[bool] = mapped_column(default=False)
    issuer_url: Mapped[str | None] = mapped_column(default=None)
    authorization_url: Mapped[str | None] = mapped_column(default=None)
    token_url: Mapped[str | None] = mapped_column(default=None)
    userinfo_url: Mapped[str | None] = mapped_column(default=None)
    jwks_uri: Mapped[str | None] = mapped_column(default=None)
    scopes: Mapped[str | None] = mapped_column(default=None)
    use_pkce: Mapped[bool] = mapped_column(default=True)
    icon_url: Mapped[str | None] = mapped_column(default=None)
    button_color: Mapped[str | None] = mapped_column(default=None)
    token_mapping: Mapped[dict[str, str] | None] = mapped_column(JSON, default=None)
    userinfo_mapping: Mapped[dict[str, str] | None] = mapped_column(JSON, default=None)
