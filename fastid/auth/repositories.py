from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, select

from fastid.auth.models import User, UserPasskey, UserRecoveryCode, UserTOTP
from fastid.database.repository import SQLAlchemyRepository
from fastid.database.specification import Specification


class UserRepository(SQLAlchemyRepository[User]):
    model_type = User

    async def find_by_id(self, user_id: UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def find_active_by_email(self, email: str) -> User | None:
        result = await self.session.scalars(select(User).where(User.email == email, User.is_active.is_(True)))
        return result.one_or_none()


class EmailUserSpecification(Specification):
    def __init__(self, email: str) -> None:
        self.email = email

    def apply(self, stmt: Any) -> Any:
        return stmt.where(User.email == self.email, User.is_active.is_(True))


class UserTOTPRepository(SQLAlchemyRepository[UserTOTP]):
    model_type = UserTOTP

    async def find_by_user_id(self, user_id: UUID) -> UserTOTP | None:
        result = await self.session.scalars(select(UserTOTP).where(UserTOTP.user_id == user_id))
        return result.one_or_none()


class UserRecoveryCodeRepository(SQLAlchemyRepository[UserRecoveryCode]):
    model_type = UserRecoveryCode

    async def count_unused_by_user(self, user_id: UUID) -> int:
        count = await self.session.scalar(
            select(func.count(UserRecoveryCode.id)).where(
                UserRecoveryCode.user_id == user_id,
                UserRecoveryCode.used_at.is_(None),
            )
        )
        return int(count or 0)

    async def find_unused_by_hash(self, user_id: UUID, code_hash: str) -> UserRecoveryCode | None:
        result = await self.session.scalars(
            select(UserRecoveryCode).where(
                UserRecoveryCode.user_id == user_id,
                UserRecoveryCode.code_hash == code_hash,
                UserRecoveryCode.used_at.is_(None),
            )
        )
        return result.one_or_none()

    async def delete_all_for_user(self, user_id: UUID) -> None:
        await self.session.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id == user_id))


class UserPasskeyRepository(SQLAlchemyRepository[UserPasskey]):
    model_type = UserPasskey

    async def list_by_user(self, user_id: UUID) -> list[UserPasskey]:
        result = await self.session.scalars(
            select(UserPasskey).where(UserPasskey.user_id == user_id).order_by(UserPasskey.created_at.asc())
        )
        return list(result.all())

    async def count_by_user(self, user_id: UUID) -> int:
        count = await self.session.scalar(select(func.count(UserPasskey.id)).where(UserPasskey.user_id == user_id))
        return int(count or 0)

    async def find_by_credential_id(self, credential_id: str) -> UserPasskey | None:
        result = await self.session.scalars(select(UserPasskey).where(UserPasskey.credential_id == credential_id))
        return result.one_or_none()

    async def find_for_user(self, passkey_id: UUID, user_id: UUID) -> UserPasskey | None:
        result = await self.session.scalars(
            select(UserPasskey).where(UserPasskey.id == passkey_id, UserPasskey.user_id == user_id)
        )
        return result.one_or_none()

    async def delete_all_for_user(self, user_id: UUID) -> None:
        await self.session.execute(delete(UserPasskey).where(UserPasskey.user_id == user_id))
