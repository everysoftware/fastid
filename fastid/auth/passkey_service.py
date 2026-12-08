import json
import secrets
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.authentication.verify_authentication_response import VerifiedAuthentication
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.exceptions import WebAuthnException
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    CredentialDeviceType,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)
from webauthn.registration.verify_registration_response import VerifiedRegistration

from fastid.auth.constants import (
    MFA_CHALLENGE_TTL_SECONDS,
    MFA_MAX_ATTEMPTS,
    WEBAUTHN_CHALLENGE_TTL_SECONDS,
)
from fastid.auth.exceptions import (
    InvalidMFAChallengeError,
    PasskeyAlreadyRegisteredError,
    PasskeyChallengeExpiredError,
    PasskeyNotFoundError,
    PasskeyVerificationError,
)
from fastid.auth.models import User, UserPasskey
from fastid.auth.repositories import (
    EmailUserSpecification,
    PasskeyByCredentialIDSpecification,
    PasskeyByIDSpecification,
    PasskeyByUserSpecification,
)
from fastid.auth.schemas import (
    MFAPasskeyVerifyRequest,
    PasskeyDTO,
    PasskeyLoginVerifyRequest,
    PasskeyOptionsResponse,
    PasskeyRegisterVerifyRequest,
)
from fastid.auth.utils import (
    extract_credential_id,
    extract_transports_from_credential,
    parse_webauthn_rp,
    passkeys_to_descriptors,
)
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.database.dependencies import UOWRawDep
from fastid.database.schemas import Sorting
from fastid.database.uow import SQLAlchemyUOW
from fastid.security.passkey_aaguid import resolve_passkey_name
from fastid.settings.utils import runtime_settings


class PasskeyUseCases:
    def __init__(self, uow: UOWRawDep, cache: CacheDep) -> None:
        self.uow = SQLAlchemyUOW(uow.session_factory)
        self.cache = cache

    async def list_for_user(self, user_id: UUID) -> list[PasskeyDTO]:
        async with self.uow:
            rows = await self.uow.user_passkeys.list_all(
                PasskeyByUserSpecification(user_id),
                sorting=Sorting(sort="created_at"),
            )
            return [PasskeyDTO.from_model(row) for row in rows]

    async def count_for_user(self, user_id: UUID) -> int:
        async with self.uow:
            return await self.uow.user_passkeys.count(PasskeyByUserSpecification(user_id))

    async def begin_registration(self, user: User, server_url: str) -> PasskeyOptionsResponse:
        rp_id, _ = parse_webauthn_rp(server_url)
        async with self.uow:
            existing = await self.uow.user_passkeys.list_all(PasskeyByUserSpecification(user.id))

        user_name = user.email or str(user.id)
        display_name = user.display_name if (user.first_name or user.last_name) else user_name
        options = generate_registration_options(
            rp_id=rp_id,
            rp_name=runtime_settings.get_branding_title(),
            user_id=user.id.bytes,
            user_name=user_name,
            user_display_name=display_name,
            exclude_credentials=passkeys_to_descriptors(existing),
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.PREFERRED,
                user_verification=UserVerificationRequirement.PREFERRED,
            ),
        )
        return await self._issue_challenge_options("webauthn:reg", options, user_id=str(user.id))

    async def verify_registration(
        self,
        user: User,
        dto: PasskeyRegisterVerifyRequest,
        server_url: str,
        user_agent: str | None = None,
    ) -> PasskeyDTO:
        expected_challenge = await self._consume_registration_challenge(dto.challenge_id, user.id)
        verification = self._verify_registration_credential(dto.credential, expected_challenge, server_url)
        return await self._persist_passkey(user, dto, verification, user_agent)

    async def _consume_registration_challenge(self, challenge_id: str, user_id: UUID) -> bytes:
        data = await self._consume_challenge(f"webauthn:reg:{challenge_id}")
        if data.get("user_id") != str(user_id):
            raise PasskeyChallengeExpiredError
        return base64url_to_bytes(data["challenge"])

    @staticmethod
    def _verify_registration_credential(
        credential: dict[str, Any],
        expected_challenge: bytes,
        server_url: str,
    ) -> VerifiedRegistration:
        rp_id, expected_origin = parse_webauthn_rp(server_url)
        try:
            return verify_registration_response(
                credential=credential,
                expected_challenge=expected_challenge,
                expected_rp_id=rp_id,
                expected_origin=expected_origin,
                require_user_verification=False,
            )
        except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
            raise PasskeyVerificationError from exc

    async def _persist_passkey(
        self,
        user: User,
        dto: PasskeyRegisterVerifyRequest,
        verification: VerifiedRegistration,
        user_agent: str | None,
    ) -> PasskeyDTO:
        credential_id_b64 = bytes_to_base64url(verification.credential_id)
        clean_name = dto.name.strip() or resolve_passkey_name(verification.aaguid, user_agent)
        transports = extract_transports_from_credential(dto.credential)

        async with self.uow:
            if await self.uow.user_passkeys.exists(PasskeyByCredentialIDSpecification(credential_id_b64)):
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
            await self.uow.user_passkeys.add(passkey)
            await self.uow.commit()
            await self.uow.user_passkeys.refresh(passkey)
            return PasskeyDTO.from_model(passkey)

    async def rename(self, user_id: UUID, passkey_id: UUID, name: str) -> PasskeyDTO:
        clean_name = name.strip()
        if not clean_name:
            raise PasskeyVerificationError
        async with self.uow:
            passkey = await self.uow.user_passkeys.find_or_none(
                PasskeyByIDSpecification(passkey_id) & PasskeyByUserSpecification(user_id)
            )
            if passkey is None:
                raise PasskeyNotFoundError
            passkey.name = clean_name
            await self.uow.commit()
            await self.uow.user_passkeys.refresh(passkey)
            return PasskeyDTO.from_model(passkey)

    async def delete(self, user_id: UUID, passkey_id: UUID) -> None:
        async with self.uow:
            passkey = await self.uow.user_passkeys.find_or_none(
                PasskeyByIDSpecification(passkey_id) & PasskeyByUserSpecification(user_id)
            )
            if passkey is None:
                raise PasskeyNotFoundError
            await self.uow.user_passkeys.delete(passkey)
            await self.uow.commit()

    async def begin_authentication(self, email: str | None, server_url: str) -> PasskeyOptionsResponse:
        rp_id, _ = parse_webauthn_rp(server_url)
        allow_credentials = await self._load_allowed_credentials(email)
        options = generate_authentication_options(
            rp_id=rp_id,
            allow_credentials=allow_credentials,
            user_verification=UserVerificationRequirement.PREFERRED,
        )
        return await self._issue_challenge_options("webauthn:auth", options)

    async def verify_authentication(self, dto: PasskeyLoginVerifyRequest, server_url: str) -> User:
        data = await self._consume_challenge(f"webauthn:auth:{dto.challenge_id}")
        return await self._verify_assertion(
            credential=dto.credential,
            expected_challenge_b64=data["challenge"],
            server_url=server_url,
            expected_user_id=None,
        )

    async def begin_mfa_authentication(self, mfa_token: str, server_url: str) -> PasskeyOptionsResponse:
        user_id = await self._peek_mfa_user_id(mfa_token)
        rp_id, _ = parse_webauthn_rp(server_url)
        async with self.uow:
            rows = await self.uow.user_passkeys.list_all(PasskeyByUserSpecification(user_id))
        if not rows:
            raise PasskeyNotFoundError

        options = generate_authentication_options(
            rp_id=rp_id,
            allow_credentials=passkeys_to_descriptors(rows),
            user_verification=UserVerificationRequirement.PREFERRED,
        )
        return await self._issue_challenge_options("webauthn:mfa", options, mfa_token=mfa_token, user_id=str(user_id))

    async def verify_mfa_authentication(self, dto: MFAPasskeyVerifyRequest, server_url: str) -> User:
        mfa_key = f"mfa:{dto.mfa_token}"
        mfa_data = await self._load_mfa_data(mfa_key)
        expected_user_id = UUID(mfa_data["user_id"])

        data = await self._consume_challenge(f"webauthn:mfa:{dto.challenge_id}")
        if data.get("mfa_token") != dto.mfa_token or data.get("user_id") != str(expected_user_id):
            raise PasskeyChallengeExpiredError

        try:
            user = await self._verify_assertion(
                credential=dto.credential,
                expected_challenge_b64=data["challenge"],
                server_url=server_url,
                expected_user_id=expected_user_id,
            )
        except PasskeyVerificationError:
            await self._record_failed_mfa_attempt(mfa_key, mfa_data)
            raise

        await self.cache.delete(mfa_key)
        return user

    async def _load_allowed_credentials(self, email: str | None) -> list[PublicKeyCredentialDescriptor] | None:
        if not email or not email.strip():
            return None
        async with self.uow:
            user = await self.uow.users.find_or_none(EmailUserSpecification(email.strip()))
            if user is None:
                return None
            rows = await self.uow.user_passkeys.list_all(PasskeyByUserSpecification(user.id))
            return passkeys_to_descriptors(rows) if rows else None

    async def _issue_challenge_options(
        self,
        prefix: str,
        options: Any,
        **payload_extra: Any,
    ) -> PasskeyOptionsResponse:
        challenge_id = secrets.token_urlsafe(32)
        payload = json.dumps({**payload_extra, "challenge": bytes_to_base64url(options.challenge)})
        await self.cache.set(f"{prefix}:{challenge_id}", payload, expire=WEBAUTHN_CHALLENGE_TTL_SECONDS)
        return PasskeyOptionsResponse(challenge_id=challenge_id, options=json.loads(options_to_json(options)))

    async def _record_failed_mfa_attempt(self, mfa_key: str, mfa_data: dict[str, Any]) -> None:
        next_attempts = int(mfa_data.get("attempts", 0)) + 1
        if next_attempts >= MFA_MAX_ATTEMPTS:
            await self.cache.delete(mfa_key)
            return
        mfa_data["attempts"] = next_attempts
        await self.cache.set(mfa_key, json.dumps(mfa_data), expire=MFA_CHALLENGE_TTL_SECONDS)

    async def _verify_assertion(
        self,
        *,
        credential: dict[str, Any],
        expected_challenge_b64: str,
        server_url: str,
        expected_user_id: UUID | None,
    ) -> User:
        credential_id_b64 = extract_credential_id(credential)
        async with self.uow:
            passkey, user = await self._load_passkey_and_user(credential_id_b64, expected_user_id)
            verification = self._verify_authentication_credential(
                credential=credential,
                expected_challenge_b64=expected_challenge_b64,
                server_url=server_url,
                passkey=passkey,
            )
            passkey.sign_count = verification.new_sign_count
            passkey.backup_state = verification.credential_backed_up
            passkey.last_used_at = datetime.now(UTC)
            await self.uow.commit()
            return user

    async def _load_passkey_and_user(
        self,
        credential_id_b64: str,
        expected_user_id: UUID | None,
    ) -> tuple[UserPasskey, User]:
        spec = (
            PasskeyByCredentialIDSpecification(credential_id_b64) & PasskeyByUserSpecification(expected_user_id)
            if expected_user_id is not None
            else PasskeyByCredentialIDSpecification(credential_id_b64)
        )
        passkey = await self.uow.user_passkeys.find_or_none(spec)
        if passkey is None:
            raise PasskeyVerificationError

        user = await self.uow.users.get_or_none(passkey.user_id)
        if user is None or not user.is_active:
            raise PasskeyVerificationError
        return passkey, user

    @staticmethod
    def _verify_authentication_credential(
        *,
        credential: dict[str, Any],
        expected_challenge_b64: str,
        server_url: str,
        passkey: UserPasskey,
    ) -> VerifiedAuthentication:
        rp_id, expected_origin = parse_webauthn_rp(server_url)
        try:
            return verify_authentication_response(
                credential=credential,
                expected_challenge=base64url_to_bytes(expected_challenge_b64),
                expected_rp_id=rp_id,
                expected_origin=expected_origin,
                credential_public_key=passkey.public_key,
                credential_current_sign_count=passkey.sign_count,
                require_user_verification=False,
            )
        except (WebAuthnException, ValueError, KeyError, TypeError) as exc:
            raise PasskeyVerificationError from exc

    async def _consume_challenge(self, key: str) -> dict[str, Any]:
        try:
            raw = await self.cache.get(key)
        except KeyNotFoundError as exc:
            raise PasskeyChallengeExpiredError from exc
        await self.cache.delete(key)
        data = json.loads(raw)
        if not isinstance(data, dict) or "challenge" not in data:
            raise PasskeyChallengeExpiredError
        return data

    async def _load_mfa_data(self, mfa_key: str) -> dict[str, Any]:
        try:
            raw = await self.cache.get(mfa_key)
        except KeyNotFoundError as exc:
            raise InvalidMFAChallengeError from exc
        data = json.loads(raw)
        if not isinstance(data, dict) or int(data.get("attempts", 0)) >= MFA_MAX_ATTEMPTS:
            await self.cache.delete(mfa_key)
            raise InvalidMFAChallengeError
        return data

    async def _peek_mfa_user_id(self, mfa_token: str) -> UUID:
        data = await self._load_mfa_data(f"mfa:{mfa_token}")
        return UUID(data["user_id"])
