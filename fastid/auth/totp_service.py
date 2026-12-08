import json
import secrets
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from fastid.auth.exceptions import (
    InvalidMFAChallengeError,
    InvalidTOTPCodeError,
    TOTPAlreadyEnabledError,
    TOTPNotEnabledError,
)
from fastid.auth.models import User, UserRecoveryCode, UserTOTP
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.config import branding_settings
from fastid.database.dependencies import UOWRawDep
from fastid.database.uow import SQLAlchemyUOW
from fastid.security.totp import (
    build_otpauth_uri,
    decrypt_totp_secret,
    encrypt_totp_secret,
    generate_recovery_codes,
    generate_totp_secret,
    hash_recovery_code,
    render_qr_svg,
    verify_totp_code,
)

MFA_CHALLENGE_TTL_SECONDS = 300
MFA_MAX_ATTEMPTS = 5


class TOTPStatusResponse(BaseModel):
    enabled: bool
    confirmed_at: datetime | None = None
    recovery_codes_remaining: int = 0


class TOTPSetupResponse(BaseModel):
    secret: str
    otpauth_uri: str
    qr_svg: str


class TOTPCodeRequest(BaseModel):
    code: str = Field(min_length=4, max_length=32)


class TOTPConfirmResponse(BaseModel):
    enabled: bool = True
    recovery_codes: list[str]


class RecoveryCodesResponse(BaseModel):
    recovery_codes: list[str]


class MFALoginRequest(BaseModel):
    mfa_token: str = Field(min_length=16, max_length=128)
    code: str = Field(min_length=4, max_length=32)


class TOTPUseCases:
    def __init__(self, uow: UOWRawDep, cache: CacheDep) -> None:
        self.uow = SQLAlchemyUOW(uow.session_factory)
        self.cache = cache

    async def get_status(self, user_id: UUID) -> TOTPStatusResponse:
        async with self.uow:
            totp = await self.uow.session.scalar(select(UserTOTP).where(UserTOTP.user_id == user_id))
            if totp is None or not totp.is_confirmed:
                return TOTPStatusResponse(enabled=False)
            remaining = await self.uow.session.scalar(
                select(func.count(UserRecoveryCode.id)).where(
                    UserRecoveryCode.user_id == user_id,
                    UserRecoveryCode.used_at.is_(None),
                )
            )
            return TOTPStatusResponse(
                enabled=True,
                confirmed_at=totp.confirmed_at,
                recovery_codes_remaining=int(remaining or 0),
            )

    async def begin_setup(self, user: User) -> TOTPSetupResponse:
        secret = generate_totp_secret()
        encrypted = encrypt_totp_secret(secret)
        async with self.uow:
            existing = await self.uow.session.scalar(select(UserTOTP).where(UserTOTP.user_id == user.id))
            if existing is not None and existing.is_confirmed:
                raise TOTPAlreadyEnabledError
            if existing is None:
                self.uow.session.add(UserTOTP(user_id=user.id, encrypted_secret=encrypted, is_confirmed=False))
            else:
                existing.encrypted_secret = encrypted
                existing.is_confirmed = False
                existing.confirmed_at = None
                existing.last_used_step = None
            await self.uow.commit()

        account_name = user.email or str(user.id)
        uri = build_otpauth_uri(secret, account_name=account_name, issuer=branding_settings.title)
        return TOTPSetupResponse(secret=secret, otpauth_uri=uri, qr_svg=render_qr_svg(uri))

    async def confirm_setup(self, user: User, code: str) -> TOTPConfirmResponse:
        async with self.uow:
            totp = await self.uow.session.scalar(select(UserTOTP).where(UserTOTP.user_id == user.id))
            if totp is None:
                raise TOTPNotEnabledError
            if totp.is_confirmed:
                raise TOTPAlreadyEnabledError
            secret = decrypt_totp_secret(totp.encrypted_secret)
            step = verify_totp_code(secret, code)
            if step is None:
                raise InvalidTOTPCodeError

            totp.is_confirmed = True
            totp.confirmed_at = datetime.now(UTC)
            totp.last_used_step = step

            codes = await self._replace_recovery_codes(user.id)
            await self.uow.commit()
        return TOTPConfirmResponse(enabled=True, recovery_codes=codes)

    async def regenerate_recovery_codes(self, user: User, code: str) -> RecoveryCodesResponse:
        async with self.uow:
            totp = await self._require_confirmed_totp(user.id)
            secret = decrypt_totp_secret(totp.encrypted_secret)
            step = verify_totp_code(secret, code, last_used_step=totp.last_used_step)
            if step is None:
                raise InvalidTOTPCodeError
            totp.last_used_step = step
            codes = await self._replace_recovery_codes(user.id)
            await self.uow.commit()
        return RecoveryCodesResponse(recovery_codes=codes)

    async def disable(self, user: User, code: str) -> None:
        async with self.uow:
            totp = await self._require_confirmed_totp(user.id)
            if not await self._verify_totp_or_recovery(user.id, totp, code):
                raise InvalidTOTPCodeError
            await self.uow.session.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id == user.id))
            await self.uow.session.delete(totp)
            await self.uow.commit()

    async def create_mfa_challenge(self, user_id: UUID) -> str:
        token = secrets.token_urlsafe(32)
        payload = json.dumps({"user_id": str(user_id), "attempts": 0})
        await self.cache.set(f"mfa:{token}", payload, expire=MFA_CHALLENGE_TTL_SECONDS)
        return token

    async def verify_mfa_challenge(self, mfa_token: str, code: str) -> User:
        key = f"mfa:{mfa_token}"
        try:
            raw = await self.cache.get(key)
        except KeyNotFoundError as exc:
            raise InvalidMFAChallengeError from exc

        data = json.loads(raw)
        attempts = int(data.get("attempts", 0))
        if attempts >= MFA_MAX_ATTEMPTS:
            await self.cache.delete(key)
            raise InvalidMFAChallengeError

        user_id = UUID(data["user_id"])
        async with self.uow:
            totp = await self.uow.session.scalar(select(UserTOTP).where(UserTOTP.user_id == user_id))
            if totp is None or not totp.is_confirmed:
                await self.cache.delete(key)
                raise InvalidMFAChallengeError

            if not await self._verify_totp_or_recovery(user_id, totp, code):
                next_attempts = attempts + 1
                if next_attempts >= MFA_MAX_ATTEMPTS:
                    await self.cache.delete(key)
                else:
                    data["attempts"] = next_attempts
                    await self.cache.set(key, json.dumps(data), expire=MFA_CHALLENGE_TTL_SECONDS)
                raise InvalidTOTPCodeError

            user = await self.uow.session.get(User, user_id)
            if user is None or not user.is_active:
                await self.cache.delete(key)
                raise InvalidMFAChallengeError
            await self.uow.commit()

        await self.cache.delete(key)
        return user

    async def _require_confirmed_totp(self, user_id: UUID) -> UserTOTP:
        totp = await self.uow.session.scalar(select(UserTOTP).where(UserTOTP.user_id == user_id))
        if totp is None or not totp.is_confirmed:
            raise TOTPNotEnabledError
        return totp

    async def _replace_recovery_codes(self, user_id: UUID) -> list[str]:
        await self.uow.session.execute(delete(UserRecoveryCode).where(UserRecoveryCode.user_id == user_id))
        codes = generate_recovery_codes()
        for plain in codes:
            self.uow.session.add(UserRecoveryCode(user_id=user_id, code_hash=hash_recovery_code(plain)))
        return codes

    async def _verify_totp_or_recovery(self, user_id: UUID, totp: UserTOTP, code: str) -> bool:
        secret = decrypt_totp_secret(totp.encrypted_secret)
        step = verify_totp_code(secret, code, last_used_step=totp.last_used_step)
        if step is not None:
            totp.last_used_step = step
            return True

        code_hash = hash_recovery_code(code)
        recovery = await self.uow.session.scalar(
            select(UserRecoveryCode).where(
                UserRecoveryCode.user_id == user_id,
                UserRecoveryCode.code_hash == code_hash,
                UserRecoveryCode.used_at.is_(None),
            )
        )
        if recovery is not None:
            recovery.used_at = datetime.now(UTC)
            return True
        return False


TOTPDep = Annotated[TOTPUseCases, Depends()]
