from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime
from typing import Annotated, Any
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import Depends
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from webauthn import (
    base64url_to_bytes,
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    AuthenticatorTransport,
    CredentialDeviceType,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

from fastid.auth.exceptions import (
    InvalidMFAChallengeError,
    PasskeyAlreadyRegisteredError,
    PasskeyChallengeExpiredError,
    PasskeyNotFoundError,
    PasskeyVerificationError,
)
from fastid.auth.models import User, UserPasskey
from fastid.auth.totp_service import MFA_CHALLENGE_TTL_SECONDS, MFA_MAX_ATTEMPTS
from fastid.cache.dependencies import CacheDep  # noqa: TCH001
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.config import branding_settings
from fastid.database.dependencies import UOWRawDep  # noqa: TCH001
from fastid.database.uow import SQLAlchemyUOW
from fastid.security.passkey_aaguid import resolve_passkey_name

WEBAUTHN_CHALLENGE_TTL_SECONDS = 300


class PasskeyDTO(BaseModel):
    id: UUID
    name: str
    transports: list[str] = Field(default_factory=list)
    aaguid: str | None = None
    backup_eligible: bool = False
    backup_state: bool = False
    created_at: datetime
    last_used_at: datetime | None = None

    @classmethod
    def from_model(cls, passkey: UserPasskey) -> PasskeyDTO:
        transports = [t for t in (passkey.transports or "").split(",") if t]
        return cls(
            id=passkey.id,
            name=passkey.name,
            transports=transports,
            aaguid=passkey.aaguid,
            backup_eligible=passkey.backup_eligible,
            backup_state=passkey.backup_state,
            created_at=passkey.created_at,
            last_used_at=passkey.last_used_at,
        )


class PasskeyOptionsResponse(BaseModel):
    challenge_id: str
    options: dict[str, Any]


class PasskeyRegisterVerifyRequest(BaseModel):
    challenge_id: str = Field(min_length=16, max_length=128)
    credential: dict[str, Any]
    name: str = Field(default="Passkey", min_length=1, max_length=100)


class PasskeyRenameRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class PasskeyLoginOptionsRequest(BaseModel):
    email: str | None = None


class PasskeyLoginVerifyRequest(BaseModel):
    challenge_id: str = Field(min_length=16, max_length=128)
    credential: dict[str, Any]


class MFAPasskeyOptionsRequest(BaseModel):
    mfa_token: str = Field(min_length=16, max_length=128)


class MFAPasskeyVerifyRequest(BaseModel):
    mfa_token: str = Field(min_length=16, max_length=128)
    challenge_id: str = Field(min_length=16, max_length=128)
    credential: dict[str, Any]


def _parse_rp(server_url: str) -> tuple[str, str]:
    parsed = urlsplit(server_url)
    rp_id = parsed.hostname or "localhost"
    origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else server_url.rstrip("/")
    return rp_id, origin


def _parse_transports(raw: str | None) -> list[AuthenticatorTransport] | None:
    if not raw:
        return None
    valid = {member.value: member for member in AuthenticatorTransport}
    result = [valid[item] for item in raw.split(",") if item in valid]
    return result or None


def _extract_transports_from_credential(credential: dict[str, Any]) -> str | None:
    response = credential.get("response")
    if not isinstance(response, dict):
        return None
    transports = response.get("transports")
    if not isinstance(transports, list):
        return None
    valid = {member.value for member in AuthenticatorTransport}
    cleaned = [str(item) for item in transports if isinstance(item, str) and item in valid]
    return ",".join(cleaned) if cleaned else None


def _extract_credential_id(credential: dict[str, Any]) -> str:
    raw_id = credential.get("rawId") or credential.get("id")
    if not isinstance(raw_id, str) or not raw_id:
        raise PasskeyVerificationError
    return raw_id


def _to_descriptors(passkeys: list[UserPasskey]) -> list[PublicKeyCredentialDescriptor]:
    return [
        PublicKeyCredentialDescriptor(
            id=base64url_to_bytes(pk.credential_id),
            transports=_parse_transports(pk.transports),
        )
        for pk in passkeys
    ]


class PasskeyUseCases:
    def __init__(self, uow: UOWRawDep, cache: CacheDep) -> None:
        self.uow = SQLAlchemyUOW(uow.session_factory)
        self.cache = cache

    async def list_for_user(self, user_id: UUID) -> list[PasskeyDTO]:
        async with self.uow:
            rows = list(
                (
                    await self.uow.session.scalars(
                        select(UserPasskey)
                        .where(UserPasskey.user_id == user_id)
                        .order_by(UserPasskey.created_at.desc())
                    )
                ).all()
            )
            return [PasskeyDTO.from_model(row) for row in rows]

    async def count_for_user(self, user_id: UUID) -> int:
        async with self.uow:
            count = await self.uow.session.scalar(
                select(func.count(UserPasskey.id)).where(UserPasskey.user_id == user_id)
            )
            return int(count or 0)

    async def begin_registration(self, user: User, server_url: str) -> PasskeyOptionsResponse:
        rp_id, _ = _parse_rp(server_url)
        async with self.uow:
            existing = list(
                (await self.uow.session.scalars(select(UserPasskey).where(UserPasskey.user_id == user.id))).all()
            )

        options = generate_registration_options(
            rp_id=rp_id,
            rp_name=branding_settings.title,
            user_id=user.id.bytes,
            user_name=user.email or str(user.id),
            user_display_name=user.display_name,
            exclude_credentials=_to_descriptors(existing) or None,
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.PREFERRED,
                user_verification=UserVerificationRequirement.PREFERRED,
            ),
        )
        challenge_id = secrets.token_urlsafe(32)
        payload = json.dumps(
            {
                "user_id": str(user.id),
                "challenge": bytes_to_base64url(options.challenge),
            }
        )
        await self.cache.set(f"webauthn:reg:{challenge_id}", payload, expire=WEBAUTHN_CHALLENGE_TTL_SECONDS)
        return PasskeyOptionsResponse(challenge_id=challenge_id, options=json.loads(options_to_json(options)))

    async def verify_registration(
        self,
        user: User,
        dto: PasskeyRegisterVerifyRequest,
        server_url: str,
        user_agent: str | None = None,
    ) -> PasskeyDTO:
        data = await self._consume_challenge(f"webauthn:reg:{dto.challenge_id}")
        if data.get("user_id") != str(user.id):
            raise PasskeyChallengeExpiredError

        rp_id, expected_origin = _parse_rp(server_url)
        try:
            verification = verify_registration_response(
                credential=dto.credential,
                expected_challenge=base64url_to_bytes(data["challenge"]),
                expected_rp_id=rp_id,
                expected_origin=expected_origin,
                require_user_verification=False,
            )
        except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
            raise PasskeyVerificationError from exc

        credential_id_b64 = bytes_to_base64url(verification.credential_id)
        clean_name = dto.name.strip() or resolve_passkey_name(verification.aaguid, user_agent)
        transports = _extract_transports_from_credential(dto.credential)

        async with self.uow:
            existing = await self.uow.session.scalar(
                select(UserPasskey).where(UserPasskey.credential_id == credential_id_b64)
            )
            if existing is not None:
                raise PasskeyAlreadyRegisteredError

            passkey = UserPasskey(
                user_id=user.id,
                credential_id=credential_id_b64,
                public_key=verification.credential_public_key,
                sign_count=verification.sign_count,
                name=clean_name,
                transports=transports,
                aaguid=verification.aaguid or None,
                backup_eligible=verification.credential_device_type == CredentialDeviceType.MULTI_DEVICE,
                backup_state=verification.credential_backed_up,
            )
            self.uow.session.add(passkey)
            await self.uow.commit()
            await self.uow.session.refresh(passkey)
            return PasskeyDTO.from_model(passkey)

    async def rename(self, user_id: UUID, passkey_id: UUID, name: str) -> PasskeyDTO:
        clean_name = name.strip()
        if not clean_name:
            raise PasskeyVerificationError
        async with self.uow:
            passkey = await self.uow.session.scalar(
                select(UserPasskey).where(UserPasskey.id == passkey_id, UserPasskey.user_id == user_id)
            )
            if passkey is None:
                raise PasskeyNotFoundError
            passkey.name = clean_name
            await self.uow.commit()
            await self.uow.session.refresh(passkey)
            return PasskeyDTO.from_model(passkey)

    async def delete(self, user_id: UUID, passkey_id: UUID) -> None:
        async with self.uow:
            passkey = await self.uow.session.scalar(
                select(UserPasskey).where(UserPasskey.id == passkey_id, UserPasskey.user_id == user_id)
            )
            if passkey is None:
                raise PasskeyNotFoundError
            await self.uow.session.delete(passkey)
            await self.uow.commit()

    async def begin_authentication(self, email: str | None, server_url: str) -> PasskeyOptionsResponse:
        rp_id, _ = _parse_rp(server_url)
        allow_credentials: list[PublicKeyCredentialDescriptor] | None = None

        normalized_email = email.strip() if isinstance(email, str) and email.strip() else None
        if normalized_email is not None:
            async with self.uow:
                user = await self.uow.session.scalar(select(User).where(User.email == normalized_email))
                if user is not None and user.is_active:
                    user_passkeys = list(
                        (
                            await self.uow.session.scalars(select(UserPasskey).where(UserPasskey.user_id == user.id))
                        ).all()
                    )
                    if user_passkeys:
                        allow_credentials = _to_descriptors(user_passkeys)

        options = generate_authentication_options(
            rp_id=rp_id,
            allow_credentials=allow_credentials,
            user_verification=UserVerificationRequirement.PREFERRED,
        )
        challenge_id = secrets.token_urlsafe(32)
        payload = json.dumps({"challenge": bytes_to_base64url(options.challenge)})
        await self.cache.set(f"webauthn:auth:{challenge_id}", payload, expire=WEBAUTHN_CHALLENGE_TTL_SECONDS)
        return PasskeyOptionsResponse(challenge_id=challenge_id, options=json.loads(options_to_json(options)))

    async def verify_authentication(self, dto: PasskeyLoginVerifyRequest, server_url: str) -> User:
        data = await self._consume_challenge(f"webauthn:auth:{dto.challenge_id}")
        credential_id_b64 = _extract_credential_id(dto.credential)
        rp_id, expected_origin = _parse_rp(server_url)

        async with self.uow:
            passkey = await self.uow.session.scalar(
                select(UserPasskey).where(UserPasskey.credential_id == credential_id_b64)
            )
            if passkey is None:
                raise PasskeyVerificationError

            user = await self.uow.session.get(User, passkey.user_id)
            if user is None or not user.is_active:
                raise PasskeyVerificationError

            try:
                verification = verify_authentication_response(
                    credential=dto.credential,
                    expected_challenge=base64url_to_bytes(data["challenge"]),
                    expected_rp_id=rp_id,
                    expected_origin=expected_origin,
                    credential_public_key=passkey.public_key,
                    credential_current_sign_count=passkey.sign_count,
                    require_user_verification=False,
                )
            except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
                raise PasskeyVerificationError from exc

            passkey.sign_count = verification.new_sign_count
            passkey.backup_eligible = verification.credential_device_type == CredentialDeviceType.MULTI_DEVICE
            passkey.backup_state = verification.credential_backed_up
            passkey.last_used_at = datetime.now(UTC)
            await self.uow.commit()
            return user

    async def begin_mfa_authentication(self, mfa_token: str, server_url: str) -> PasskeyOptionsResponse:
        mfa_key = f"mfa:{mfa_token}"
        mfa_data = await self._load_mfa_session(mfa_key)
        user_id = UUID(mfa_data["user_id"])

        async with self.uow:
            user_passkeys = list(
                (await self.uow.session.scalars(select(UserPasskey).where(UserPasskey.user_id == user_id))).all()
            )
        if not user_passkeys:
            raise PasskeyNotFoundError

        rp_id, _ = _parse_rp(server_url)
        options = generate_authentication_options(
            rp_id=rp_id,
            allow_credentials=_to_descriptors(user_passkeys),
            user_verification=UserVerificationRequirement.PREFERRED,
        )
        challenge_id = secrets.token_urlsafe(32)
        payload = json.dumps(
            {
                "mfa_token": mfa_token,
                "user_id": str(user_id),
                "challenge": bytes_to_base64url(options.challenge),
            }
        )
        await self.cache.set(f"webauthn:mfa:{challenge_id}", payload, expire=WEBAUTHN_CHALLENGE_TTL_SECONDS)
        return PasskeyOptionsResponse(challenge_id=challenge_id, options=json.loads(options_to_json(options)))

    async def verify_mfa_authentication(self, dto: MFAPasskeyVerifyRequest, server_url: str) -> User:
        mfa_key = f"mfa:{dto.mfa_token}"
        mfa_data = await self._load_mfa_session(mfa_key)
        attempts = int(mfa_data.get("attempts", 0))
        user_id = UUID(mfa_data["user_id"])

        challenge_data = await self._consume_challenge(f"webauthn:mfa:{dto.challenge_id}")
        if challenge_data.get("mfa_token") != dto.mfa_token or challenge_data.get("user_id") != str(user_id):
            raise PasskeyChallengeExpiredError

        credential_id_b64 = _extract_credential_id(dto.credential)
        rp_id, expected_origin = _parse_rp(server_url)

        async with self.uow:
            passkey = await self.uow.session.scalar(
                select(UserPasskey).where(
                    UserPasskey.credential_id == credential_id_b64,
                    UserPasskey.user_id == user_id,
                )
            )
            if passkey is None:
                await self._record_mfa_failure(mfa_key, mfa_data, attempts)
                raise PasskeyVerificationError

            try:
                verification = verify_authentication_response(
                    credential=dto.credential,
                    expected_challenge=base64url_to_bytes(challenge_data["challenge"]),
                    expected_rp_id=rp_id,
                    expected_origin=expected_origin,
                    credential_public_key=passkey.public_key,
                    credential_current_sign_count=passkey.sign_count,
                    require_user_verification=False,
                )
            except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
                await self._record_mfa_failure(mfa_key, mfa_data, attempts)
                raise PasskeyVerificationError from exc

            user = await self.uow.session.get(User, user_id)
            if user is None or not user.is_active:
                await self.cache.delete(mfa_key)
                raise InvalidMFAChallengeError

            passkey.sign_count = verification.new_sign_count
            passkey.backup_eligible = verification.credential_device_type == CredentialDeviceType.MULTI_DEVICE
            passkey.backup_state = verification.credential_backed_up
            passkey.last_used_at = datetime.now(UTC)
            await self.uow.commit()

        await self.cache.delete(mfa_key)
        return user

    async def _consume_challenge(self, key: str) -> dict[str, Any]:
        try:
            raw = await self.cache.pop(key)
        except KeyNotFoundError as exc:
            raise PasskeyChallengeExpiredError from exc
        result: dict[str, Any] = json.loads(raw)
        return result

    async def _load_mfa_session(self, mfa_key: str) -> dict[str, Any]:
        try:
            raw = await self.cache.get(mfa_key)
        except KeyNotFoundError as exc:
            raise InvalidMFAChallengeError from exc
        data: dict[str, Any] = json.loads(raw)
        if int(data.get("attempts", 0)) >= MFA_MAX_ATTEMPTS:
            await self.cache.delete(mfa_key)
            raise InvalidMFAChallengeError
        return data

    async def _record_mfa_failure(self, mfa_key: str, mfa_data: dict[str, Any], attempts: int) -> None:
        next_attempts = attempts + 1
        if next_attempts >= MFA_MAX_ATTEMPTS:
            await self.cache.delete(mfa_key)
        else:
            mfa_data["attempts"] = next_attempts
            await self.cache.set(mfa_key, json.dumps(mfa_data), expire=MFA_CHALLENGE_TTL_SECONDS)


PasskeyDep = Annotated[PasskeyUseCases, Depends()]
