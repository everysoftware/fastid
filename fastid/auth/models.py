from __future__ import annotations

from datetime import datetime  # noqa: TCH003
from typing import TYPE_CHECKING, Self
from uuid import UUID  # noqa: TCH003

import anyio.to_thread
from sqlalchemy import DateTime, ForeignKey, Integer, LargeBinary, UniqueConstraint
from sqlalchemy.ext.hybrid import hybrid_property
from sqlalchemy.orm import Mapped, mapped_column, relationship

from fastid.auth.exceptions import WrongPasswordError
from fastid.auth.schemas import Contact, ContactType
from fastid.database.base import Entity, VersionedEntity
from fastid.database.utils import uuid
from fastid.notify.config import notify_settings
from fastid.notify.schemas import SendOTPRequest, UserAction
from fastid.security.crypto import crypt_ctx
from fastid.settings.utils import runtime_settings

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from fastid.auth.schemas import UserCreate
    from fastid.notify.models import Notification
    from fastid.oauth.models import OAuthAccount
    from fastid.oauth.schemas import OpenIDBearer


class User(VersionedEntity):
    __tablename__ = "users"

    avatar_image: Mapped[bytes | None] = mapped_column(LargeBinary)

    @property
    def has_avatar(self) -> bool:
        return self.avatar_image is not None

    first_name: Mapped[str]
    last_name: Mapped[str | None]
    email: Mapped[str | None] = mapped_column(index=True)
    telegram_id: Mapped[int | None] = mapped_column(index=True)
    hashed_password: Mapped[str | None]
    is_active: Mapped[bool] = mapped_column(default=True)
    is_superuser: Mapped[bool] = mapped_column(default=False)
    is_verified: Mapped[bool] = mapped_column(default=False)

    oauth_accounts: Mapped[list[OAuthAccount]] = relationship(back_populates="user", cascade="delete")
    notifications: Mapped[list[Notification]] = relationship(back_populates="user", cascade="delete")
    totp: Mapped[UserTOTP | None] = relationship(back_populates="user", uselist=False, cascade="all, delete-orphan")
    recovery_codes: Mapped[list[UserRecoveryCode]] = relationship(back_populates="user", cascade="all, delete-orphan")
    passkeys: Mapped[list[UserPasskey]] = relationship(back_populates="user", cascade="all, delete-orphan")

    @property
    def has_totp(self) -> bool:
        return self.totp is not None and self.totp.is_confirmed

    @hybrid_property
    def is_oauth(self) -> bool:
        return bool(self.hashed_password)

    @hybrid_property
    def display_name(self) -> str:
        if self.last_name:
            return f"{self.first_name} {self.last_name}"
        if self.first_name:
            return self.first_name
        msg = f"User id={self.id} has no available names"
        raise ValueError(msg)

    @classmethod
    def from_create(cls, dto: UserCreate) -> Self:
        user = cls(
            first_name=dto.first_name,
            last_name=dto.last_name,
            email=dto.email,
        )
        user.set_password(dto.password)
        return user

    @classmethod
    def from_open_id(cls, open_id: OpenIDBearer) -> Self:
        user = cls(
            id=uuid(),
            first_name=open_id.first_name,
            last_name=open_id.last_name,
            email=open_id.email,
        )
        if open_id.email_verified:
            user.verify()
        user.connect_open_id(open_id)
        return user

    def connect_open_id(self, open_id: OpenIDBearer) -> None:
        if open_id.provider == "telegram" and open_id.id.isdigit():
            self.telegram_id = int(open_id.id)

    def disconnect_open_id(self, provider: str) -> None:
        if provider == "telegram":
            self.telegram_id = None

    def set_password(self, password: str) -> None:
        self.hashed_password = crypt_ctx.hash(password)

    def change_email(self, new_email: str) -> None:
        self.email = new_email

    async def verify_password(self, password: str) -> None:
        valid = await anyio.to_thread.run_sync(
            crypt_ctx.verify,
            password,
            self.hashed_password,
        )
        if not valid:
            raise WrongPasswordError

    def grant_superuser(self) -> None:
        self.is_superuser = True

    def revoke_superuser(self) -> None:
        self.is_superuser = False

    def verify(self) -> None:
        self.is_verified = True

    def is_email_available(self) -> bool:
        return self.email is not None and runtime_settings.is_smtp_enabled()

    def is_telegram_available(self) -> bool:
        return self.telegram_id is not None and runtime_settings.get_bool("integrations.telegram_notification_enabled")

    def email_contact(self) -> Contact:
        if not self.is_email_available():
            msg = f"User id={self.id} has no available email"
            raise ValueError(msg)
        return Contact(type=ContactType.email, recipient={"email": self.email})

    def telegram_contact(self) -> Contact:
        if not self.is_telegram_available():
            msg = f"User id={self.id} has no available telegram"
            raise ValueError(msg)
        return Contact(type=ContactType.telegram, recipient={"telegram_id": self.telegram_id})

    def find_contacts(self) -> Mapping[ContactType, Contact]:
        contacts = {}
        if self.is_email_available():
            contacts[ContactType.email] = self.email_contact()
        if self.is_telegram_available():
            contacts[ContactType.telegram] = self.telegram_contact()
        if not contacts:
            msg = f"User id={self.id} has no available contacts"
            raise ValueError(msg)
        return contacts

    def sort_contacts(self) -> Sequence[Contact]:
        contacts = list(self.find_contacts().values())
        contacts.sort(key=lambda x: notify_settings.contact_priority[x.type])
        return contacts

    def find_priority_contact(self) -> Contact:
        return self.sort_contacts()[0]

    def find_contact_for_otp(self, dto: SendOTPRequest) -> Contact:
        if dto.action == UserAction.change_email and dto.email:
            return Contact(type=ContactType.email, recipient={"email": dto.email})
        return self.find_priority_contact()


class UserTOTP(Entity):
    __tablename__ = "user_totp"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), unique=True, index=True)
    encrypted_secret: Mapped[str]
    is_confirmed: Mapped[bool] = mapped_column(default=False)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    last_used_step: Mapped[int | None] = mapped_column(Integer, default=None)

    user: Mapped[User] = relationship(back_populates="totp")


class UserRecoveryCode(Entity):
    __tablename__ = "user_recovery_codes"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    code_hash: Mapped[str]
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    user: Mapped[User] = relationship(back_populates="recovery_codes")


class UserPasskey(Entity):
    __tablename__ = "user_passkeys"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    credential_id: Mapped[str] = mapped_column(unique=True, index=True)
    public_key: Mapped[bytes] = mapped_column(LargeBinary)
    sign_count: Mapped[int] = mapped_column(Integer, default=0)
    name: Mapped[str]
    transports: Mapped[str | None] = mapped_column(default=None)
    aaguid: Mapped[str | None] = mapped_column(default=None)
    backup_eligible: Mapped[bool] = mapped_column(default=False)
    backup_state: Mapped[bool] = mapped_column(default=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)

    user: Mapped[User] = relationship(back_populates="passkeys")


class Permission(Entity):
    __tablename__ = "permissions"
    __table_args__ = (UniqueConstraint("code", "app_id"),)

    code: Mapped[str] = mapped_column(index=True)
    name: Mapped[str]
    description: Mapped[str | None] = mapped_column(default=None)
    app_id: Mapped[UUID | None] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), default=None, index=True)


class Role(Entity):
    __tablename__ = "roles"
    __table_args__ = (UniqueConstraint("slug", "app_id"),)

    slug: Mapped[str] = mapped_column(index=True)
    name: Mapped[str]
    description: Mapped[str | None] = mapped_column(default=None)
    app_id: Mapped[UUID | None] = mapped_column(ForeignKey("apps.id", ondelete="CASCADE"), default=None, index=True)


class RolePermission(Entity):
    __tablename__ = "role_permissions"
    __table_args__ = (UniqueConstraint("role_id", "permission_id"),)

    role_id: Mapped[UUID] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), index=True)
    permission_id: Mapped[UUID] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), index=True)


class UserRole(Entity):
    __tablename__ = "user_roles"
    __table_args__ = (UniqueConstraint("user_id", "role_id"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    role_id: Mapped[UUID] = mapped_column(ForeignKey("roles.id", ondelete="CASCADE"), index=True)


class UserPermission(Entity):
    __tablename__ = "user_permissions"
    __table_args__ = (UniqueConstraint("user_id", "permission_id"),)

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    permission_id: Mapped[UUID] = mapped_column(ForeignKey("permissions.id", ondelete="CASCADE"), index=True)
