import asyncio
import json
from abc import abstractmethod
from typing import Any

from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import TimeoutError as RedisTimeoutError

from fastid.apps.exceptions import (
    InvalidAuthorizationCodeError,
    InvalidClientCredentialsError,
)
from fastid.apps.repositories import AppClientIDSpecification
from fastid.apps.schemas import AppDTO, ClientSnapshot
from fastid.auth.config import auth_settings
from fastid.auth.exceptions import (
    EmailNotFoundError,
    InvalidConsentError,
    InvalidScopeError,
    InvalidTokenError,
    NoPermissionError,
    NotSupportedResponseTypeError,
)
from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import (
    AuthorizationResponse,
    OAuth2AuthorizationCodeRequest,
    OAuth2Callback,
    OAuth2ClientCredentialsRequest,
    OAuth2ConsentRequest,
    OAuth2PasswordRequest,
    OAuth2RefreshTokenRequest,
    PayloadResponse,
    SubscriberType,
    TokenResponse,
    UserDTO,
)
from fastid.auth.server import ServerURLDep
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError, LockError, LockLostError
from fastid.cache.locks import DistributedLock
from fastid.core.base import UseCase
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.database.uow import SQLAlchemyUOW
from fastid.security.crypto import generate_secret_token
from fastid.security.exceptions import InvalidPKCEChallengeError, InvalidPKCEVerifierError, JWTError
from fastid.security.jwt import jwt_backend
from fastid.security.pkce import validate_pkce_challenge, verify_pkce_verifier
from fastid.security.schemas import TokenBundle, UserTokenClaims
from fastid.settings.utils import runtime_settings

_CLIENT_CACHE_FILLS: dict[tuple[int, str, str], asyncio.Task[ClientSnapshot]] = {}


class Grant(UseCase):
    def __init__(self, uow: UOWDep, cache: CacheDep, server_url: ServerURLDep) -> None:
        self.uow = uow
        self.cache = cache
        self.server_url = server_url
        self.token_backend = jwt_backend

    @abstractmethod
    async def authorize(self, form: Any) -> AuthorizationResponse: ...

    async def validate_client(self, client_id: str) -> ClientSnapshot:
        if self.uow.is_active and self.uow.session.in_transaction():
            return await self._validate_client(client_id)
        cache_key = f"apps:{client_id}"
        # Share overlapping lookups instead of issuing a Redis round-trip for
        # every waiter after expiry. Shield it from individual request cancellation.
        key = (id(self.cache.client), str(getattr(self.cache, "key", "")), cache_key)
        task = _CLIENT_CACHE_FILLS.get(key)
        if task is None or task.done():
            task = asyncio.create_task(self._validate_client(client_id))
            _CLIENT_CACHE_FILLS[key] = task

            def completed(done: asyncio.Task[ClientSnapshot]) -> None:
                if _CLIENT_CACHE_FILLS.get(key) is done:
                    del _CLIENT_CACHE_FILLS[key]
                if not done.cancelled():
                    done.exception()  # Retrieve failures even if all callers disconnected.

            task.add_done_callback(completed)
        return await asyncio.shield(task)

    async def _validate_client(self, client_id: str) -> ClientSnapshot:
        cache_key = f"apps:{client_id}"
        if (snapshot := await self._read_cached_client(client_id, cache_key)) is not None:
            return snapshot
        # Caller-owned transactions may contain uncommitted state; use them
        # directly rather than waiting for a distributed cache-fill lock.
        if self.uow.is_active and self.uow.session.in_transaction():
            return await self._read_client(self.uow, client_id)

        return await self._fill_client_cache(client_id, cache_key)

    async def _read_cached_client(self, client_id: str, cache_key: str) -> ClientSnapshot | None:
        try:
            return ClientSnapshot.model_validate(await self.cache.get(cache_key))
        except KeyNotFoundError:
            return None
        except (RedisConnectionError, RedisTimeoutError) as exc:
            if not self._redis_pool_exhausted(exc):
                raise
            return await self._read_client_fresh(client_id)

    async def _fill_client_cache(self, client_id: str, cache_key: str) -> ClientSnapshot:
        if (snapshot := await self._read_cached_client(client_id, cache_key)) is not None:
            return snapshot
        try:
            async with self.cache.lock(cache_key, blocking=True, blocking_timeout=10, timeout=120) as lock:
                return await self._populate_client_cache_locked(client_id, cache_key, lock)
        except LockError:
            # Another worker may be filling this key. Preserve token
            # issuance if its distributed lock exceeds our bounded wait.
            return await self._read_client_fresh(client_id)
        except (RedisConnectionError, RedisTimeoutError) as exc:
            if not self._redis_pool_exhausted(exc):
                raise
            return await self._read_client_fresh(client_id)

    async def _populate_client_cache_locked(
        self, client_id: str, cache_key: str, lock: DistributedLock
    ) -> ClientSnapshot:
        if (snapshot := await self._read_cached_client(client_id, cache_key)) is not None:
            return snapshot
        snapshot = await self._read_client_fresh(client_id)
        try:
            await self.cache.set(
                cache_key,
                snapshot.model_dump(mode="json"),
                expire=auth_settings.app_expires_in_seconds,
                lock=lock,
            )
        except LockLostError:
            return await self._read_client_fresh(client_id)
        return snapshot

    @staticmethod
    def _redis_pool_exhausted(error: RedisConnectionError | RedisTimeoutError) -> bool:
        return isinstance(error, RedisTimeoutError) or str(error) == "No connection available."

    async def _read_client_fresh(self, client_id: str) -> ClientSnapshot:
        async with SQLAlchemyUOW(self.uow.session_factory) as read_uow:
            return await self._read_client(read_uow, client_id)

    @staticmethod
    async def _read_client(uow: SQLAlchemyUOW, client_id: str) -> ClientSnapshot:
        try:
            app = await uow.apps.find(AppClientIDSpecification(client_id))
        except NoResultFoundError as e:
            raise InvalidClientCredentialsError from e
        return ClientSnapshot.model_validate(app)

    async def authenticate_client(self, client_id: str, client_secret: str) -> ClientSnapshot:
        app = await self.validate_client(client_id)
        app.verify_secret(client_secret)
        return app

    def grant(self, user: User, scope: str, *, oauth_client_id: str | None = None) -> AuthorizationResponse:
        self._check_scope(user, scope)
        bundle = self.token_backend.issue_user_bundle(
            user.id,
            scope=scope,
            issuer=self.server_url,
            oauth_client_id=oauth_client_id,
            user_claims=UserTokenClaims(
                name=user.display_name,
                given_name=user.first_name,
                family_name=user.last_name,
                email=user.email,
                email_verified=user.is_verified,
            ),
        )
        return self._get_auth_response(scope, bundle, user, oauth_client_id=oauth_client_id)

    def _get_auth_response(
        self, scope: str, bundle: TokenBundle, user: User, *, oauth_client_id: str | None = None
    ) -> AuthorizationResponse:
        user_dto = UserDTO.model_validate(user)
        if oauth_client_id is not None:
            fields = {"id", "created_at", "updated_at"}
            if "email" in scope.split():
                fields.update({"email", "is_verified"})
            if "name" in scope.split():
                fields.update({"first_name", "last_name"})
            user_dto = UserDTO.model_validate(user_dto.model_dump(include=fields))
        payload = self._get_payload_response(bundle)
        token = self._get_token_response(bundle)
        return AuthorizationResponse(user=user_dto, payload=payload, token=token)

    @staticmethod
    def _check_scope(user: User, scope: str) -> None:
        if "admin" in scope and not user.is_superuser:
            raise NoPermissionError

    @staticmethod
    def _get_payload_response(bundle: TokenBundle) -> PayloadResponse:
        return PayloadResponse(
            access_token=bundle.access.claims,
            id_token=bundle.id_token.claims if bundle.id_token is not None else None,
            refresh_token=bundle.refresh.claims if bundle.refresh is not None else None,
        )

    @staticmethod
    def _get_token_response(bundle: TokenBundle) -> TokenResponse:
        return TokenResponse(
            token_id=bundle.token_id,
            expires_in=bundle.access.expires_in,
            scope=bundle.scope,
            access_token=bundle.access.token,
            id_token=bundle.id_token.token if bundle.id_token is not None else None,
            refresh_token=bundle.refresh.token if bundle.refresh is not None else None,
        )


class PasswordGrant(Grant):
    async def authorize(self, form: OAuth2PasswordRequest) -> AuthorizationResponse:
        user = await self._find_by_email(form.username)
        await user.verify_password(form.password)
        oauth_client_id: str | None = None
        if form.client_id:
            await self.authenticate_client(form.client_id, form.client_secret)
            oauth_client_id = form.client_id
        return self.grant(user, form.scope, oauth_client_id=oauth_client_id)

    async def _find_by_email(self, email: str) -> User:
        try:
            return await self.uow.users.find(EmailUserSpecification(email))
        except NoResultFoundError as e:
            raise EmailNotFoundError from e


class AuthorizationCodeGrant(Grant):
    async def validate_consent(self, consent: OAuth2ConsentRequest) -> OAuth2ConsentRequest:
        if consent.response_type != "code":
            raise NotSupportedResponseTypeError
        if not consent.client_id or not consent.redirect_uri:
            raise InvalidConsentError
        scopes = consent.scopes
        if not scopes or not set(scopes) <= {"openid", "email", "name", "offline_access"}:
            raise InvalidScopeError
        consent.scope = " ".join(dict.fromkeys(scopes))
        try:
            validate_pkce_challenge(consent.code_challenge, consent.code_challenge_method)
        except InvalidPKCEChallengeError as e:
            raise InvalidConsentError from e
        app = await self.validate_client(consent.client_id)
        app.verify_redirect_uri(consent.redirect_uri)
        return consent

    async def approve_consent(self, consent: OAuth2ConsentRequest, user: User) -> str:
        code = generate_secret_token(32)
        await self.cache.set(
            f"ac:{consent.client_id}:{code}",
            json.dumps(
                {
                    "user_id": str(user.id),
                    "scope": consent.scope,
                    "redirect_uri": consent.redirect_uri,
                    "code_challenge": consent.code_challenge,
                }
            ),
            expire=runtime_settings.get_int("auth.authorization_code_expires_in"),
        )
        callback = OAuth2Callback(code=code, state=consent.state, redirect_uri=consent.redirect_uri)
        return callback.get_url()

    async def authorize(self, form: OAuth2AuthorizationCodeRequest) -> AuthorizationResponse:
        await self.authenticate_client(form.client_id, form.client_secret)
        try:
            data = await self.cache.pop(f"ac:{form.client_id}:{form.code}")
        except KeyNotFoundError as e:
            raise InvalidAuthorizationCodeError from e
        record = json.loads(data)
        if form.redirect_uri != record["redirect_uri"]:
            raise InvalidAuthorizationCodeError
        try:
            verify_pkce_verifier(record["code_challenge"], form.code_verifier)
        except InvalidPKCEVerifierError as e:
            raise InvalidAuthorizationCodeError from e
        user = await self.uow.users.get(record["user_id"])
        return self.grant(user, record["scope"], oauth_client_id=form.client_id)


class RefreshTokenGrant(Grant):
    async def authorize(
        self,
        form: OAuth2RefreshTokenRequest,
    ) -> AuthorizationResponse:
        await self.authenticate_client(form.client_id, form.client_secret)
        try:
            content = self.token_backend.validate_refresh_token(form.refresh_token, issuer=self.server_url)
        except JWTError as e:
            raise InvalidTokenError from e
        assert content.scope is not None
        if content.sub is None:
            raise InvalidTokenError
        user = await self.uow.users.get(content.sub)
        if content.oauth_client_id is not None and content.oauth_client_id != form.client_id:
            raise InvalidTokenError
        return self.grant(user, content.scope, oauth_client_id=content.oauth_client_id)


class ClientCredentialsGrant(Grant):
    async def authorize_token(self, form: OAuth2ClientCredentialsRequest) -> TokenResponse:
        app = await self.authenticate_client(form.client_id, form.client_secret)
        self._check_app_scope(app, form.scope)
        bundle = await self.token_backend.issue_app_bundle(app.id, scope=form.scope, issuer=self.server_url)
        return self._get_token_response(bundle)

    async def authorize(self, form: OAuth2ClientCredentialsRequest) -> AuthorizationResponse:
        app = await self.authenticate_client(form.client_id, form.client_secret)
        self._check_app_scope(app, form.scope)
        bundle = await self.token_backend.issue_app_bundle(app.id, scope=form.scope, issuer=self.server_url)
        return self._get_app_auth_response(bundle, app)

    @staticmethod
    def _check_app_scope(app: ClientSnapshot, scope: str) -> None:
        pass

    def _get_app_auth_response(self, bundle: TokenBundle, app: ClientSnapshot) -> AuthorizationResponse:
        app_dto = AppDTO.model_validate(app)
        payload = self._get_payload_response(bundle)
        token = self._get_token_response(bundle)
        return AuthorizationResponse(app=app_dto, payload=payload, token=token, sub_type=SubscriberType.app)
