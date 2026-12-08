import json
import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastid.auth.constants import MFA_CHALLENGE_TTL_SECONDS, MFA_MAX_ATTEMPTS
from fastid.auth.exceptions import (
    InvalidMFAChallengeError,
    InvalidTOTPCodeError,
    TOTPAlreadyEnabledError,
    TOTPNotEnabledError,
)
from fastid.auth.models import User, UserRecoveryCode, UserTOTP
from fastid.auth.repositories import (
    RecoveryCodeByHashSpecification,
    RecoveryCodeByUserSpecification,
    TOTPByUserSpecification,
    UnusedRecoveryCodeSpecification,
)
from fastid.auth.schemas import (
    RecoveryCodesResponse,
    TOTPConfirmResponse,
    TOTPSetupResponse,
    TOTPStatusResponse,
)
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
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
from fastid.settings.utils import runtime_settings


class TOTPUseCases:
    def __init__(self, uow: UOWRawDep, cache: CacheDep) -> None:
        self.uow = SQLAlchemyUOW(uow.session_factory)
        self.cache = cache

    async def get_status(self, user_id: UUID) -> TOTPStatusResponse:
        async with self.uow:
            totp = await self.uow.user_totp.find_or_none(TOTPByUserSpecification(user_id))
            if totp is None or not totp.is_confirmed:
                return TOTPStatusResponse(enabled=False)
            remaining = await self.uow.user_recovery_codes.count(
                RecoveryCodeByUserSpecification(user_id) & UnusedRecoveryCodeSpecification()
            )
            return TOTPStatusResponse(
                enabled=True,
                confirmed_at=totp.confirmed_at,
                recovery_codes_remaining=remaining,
            )

    async def begin_setup(self, user: User) -> TOTPSetupResponse:
        secret = generate_totp_secret()
        encrypted = encrypt_totp_secret(secret)
        async with self.uow:
            existing = await self.uow.user_totp.find_or_none(TOTPByUserSpecification(user.id))
            if existing is not None and existing.is_confirmed:
                raise TOTPAlreadyEnabledError
            if existing is None:
                await self.uow.user_totp.add(UserTOTP(user_id=user.id, encrypted_secret=encrypted, is_confirmed=False))
            else:
                existing.encrypted_secret = encrypted
                existing.is_confirmed = False
                existing.confirmed_at = None
                existing.last_used_step = None
            await self.uow.commit()

        account_name = user.email or str(user.id)
        uri = build_otpauth_uri(secret, account_name=account_name, issuer=runtime_settings.get_branding_title())
        return TOTPSetupResponse(secret=secret, otpauth_uri=uri, qr_svg=render_qr_svg(uri))

    async def confirm_setup(self, user: User, code: str) -> TOTPConfirmResponse:
        async with self.uow:
            totp = await self.uow.user_totp.find_or_none(TOTPByUserSpecification(user.id))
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
            await self.uow.user_recovery_codes.delete_many(RecoveryCodeByUserSpecification(user.id))
            await self.uow.user_totp.delete(totp)
            await self.uow.commit()

    async def create_mfa_challenge(self, user_id: UUID) -> str:
        token = secrets.token_urlsafe(32)
        payload = json.dumps({"user_id": str(user_id), "attempts": 0})
        await self.cache.set(f"mfa:{token}", payload, expire=MFA_CHALLENGE_TTL_SECONDS)
        return token

    async def verify_mfa_challenge(self, mfa_token: str, code: str) -> User:
        key = f"mfa:{mfa_token}"
        data = await self._load_mfa_data(key)
        user_id = UUID(data["user_id"])

        async with self.uow:
            totp = await self._get_confirmed_totp_for_mfa(key, user_id)
            if not await self._verify_totp_or_recovery(user_id, totp, code):
                await self._record_failed_mfa_attempt(key, data)
                raise InvalidTOTPCodeError

            user = await self._get_active_user_for_mfa(key, user_id)
            await self.uow.commit()

        await self.cache.delete(key)
        return user

    async def _load_mfa_data(self, key: str) -> dict[str, Any]:
        try:
            raw = await self.cache.get(key)
        except KeyNotFoundError as exc:
            raise InvalidMFAChallengeError from exc
        data: dict[str, Any] = json.loads(raw)
        if int(data.get("attempts", 0)) >= MFA_MAX_ATTEMPTS:
            await self.cache.delete(key)
            raise InvalidMFAChallengeError
        return data

    async def _record_failed_mfa_attempt(self, key: str, data: dict[str, Any]) -> None:
        next_attempts = int(data.get("attempts", 0)) + 1
        if next_attempts >= MFA_MAX_ATTEMPTS:
            await self.cache.delete(key)
            return
        data["attempts"] = next_attempts
        await self.cache.set(key, json.dumps(data), expire=MFA_CHALLENGE_TTL_SECONDS)

    async def _get_confirmed_totp_for_mfa(self, key: str, user_id: UUID) -> UserTOTP:
        totp = await self.uow.user_totp.find_or_none(TOTPByUserSpecification(user_id))
        if totp is None or not totp.is_confirmed:
            await self.cache.delete(key)
            raise InvalidMFAChallengeError
        return totp

    async def _get_active_user_for_mfa(self, key: str, user_id: UUID) -> User:
        user = await self.uow.users.get_or_none(user_id)
        if user is None or not user.is_active:
            await self.cache.delete(key)
            raise InvalidMFAChallengeError
        return user

    async def _require_confirmed_totp(self, user_id: UUID) -> UserTOTP:
        totp = await self.uow.user_totp.find_or_none(TOTPByUserSpecification(user_id))
        if totp is None or not totp.is_confirmed:
            raise TOTPNotEnabledError
        return totp

    async def _replace_recovery_codes(self, user_id: UUID) -> list[str]:
        await self.uow.user_recovery_codes.delete_many(RecoveryCodeByUserSpecification(user_id))
        codes = generate_recovery_codes()
        await self.uow.user_recovery_codes.add_all(
            UserRecoveryCode(user_id=user_id, code_hash=hash_recovery_code(plain)) for plain in codes
        )
        return codes

    async def _verify_totp_or_recovery(self, user_id: UUID, totp: UserTOTP, code: str) -> bool:
        secret = decrypt_totp_secret(totp.encrypted_secret)
        step = verify_totp_code(secret, code, last_used_step=totp.last_used_step)
        if step is not None:
            totp.last_used_step = step
            return True

        code_hash = hash_recovery_code(code)
        recovery = await self.uow.user_recovery_codes.find_or_none(
            RecoveryCodeByUserSpecification(user_id)
            & RecoveryCodeByHashSpecification(code_hash)
            & UnusedRecoveryCodeSpecification()
        )
        if recovery is not None:
            recovery.used_at = datetime.now(UTC)
            return True
        return False
