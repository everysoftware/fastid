import asyncio
import base64
import hashlib
import json
import re
import secrets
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
from fastid.core.base import UseCase
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.database.uow import SQLAlchemyUOW
from fastid.database.utils import UUIDv7, uuid
from fastid.security.exceptions import JWTError
from fastid.security.jwt import jwt_backend
from fastid.security.schemas import JWTPayload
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
        try:
            return ClientSnapshot.model_validate(await self.cache.get(cache_key))
        except KeyNotFoundError:
            pass
        except (RedisConnectionError, RedisTimeoutError) as exc:
            if not self._redis_pool_exhausted(exc):
                raise
            return await self._read_client_fresh(client_id)
        # Caller-owned transactions may contain uncommitted state; use them
        # directly rather than waiting for a distributed cache-fill lock.
        if self.uow.is_active and self.uow.session.in_transaction():
            return await self._read_client(self.uow, client_id)

        return await self._fill_client_cache(client_id, cache_key)

    async def _fill_client_cache(self, client_id: str, cache_key: str) -> ClientSnapshot:  # noqa: PLR0911 - explicit cache/lock fallback paths
        try:
            return ClientSnapshot.model_validate(await self.cache.get(cache_key))
        except KeyNotFoundError:
            pass
        except (RedisConnectionError, RedisTimeoutError) as exc:
            if not self._redis_pool_exhausted(exc):
                raise
            return await self._read_client_fresh(client_id)
        try:
            async with self.cache.lock(cache_key, blocking=True, blocking_timeout=10, timeout=120) as lock:
                try:
                    return ClientSnapshot.model_validate(await self.cache.get(cache_key))
                except KeyNotFoundError:
                    pass
                except (RedisConnectionError, RedisTimeoutError) as exc:
                    if not self._redis_pool_exhausted(exc):
                        raise
                    return await self._read_client_fresh(client_id)
                async with SQLAlchemyUOW(self.uow.session_factory) as read_uow:
                    snapshot = await self._read_client(read_uow, client_id)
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
        except LockError:
            # Another worker may be filling this key. Preserve token
            # issuance if its distributed lock exceeds our bounded wait.
            return await self._read_client_fresh(client_id)
        except (RedisConnectionError, RedisTimeoutError) as exc:
            if not self._redis_pool_exhausted(exc):
                raise
            return await self._read_client_fresh(client_id)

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
        tokens = self._issue_tokens(user, scope, oauth_client_id=oauth_client_id)
        return self._get_auth_response(scope, tokens, user, oauth_client_id=oauth_client_id)

    def _issue_tokens(self, user: User, scope: str, *, oauth_client_id: str | None = None) -> dict[str, dict[str, Any]]:
        self._check_scope(user, scope)
        tokens = {
            token_type: {"is_issued": False, "token": None, "payload": None}
            for token_type in ["access", "refresh", "id"]
        }
        self._issue_at(user, scope, tokens, oauth_client_id=oauth_client_id)
        if "offline_access" in scope.split():
            self._issue_rt(user, scope, tokens, oauth_client_id=oauth_client_id)
        if "openid" in scope.split():
            self._issue_it(user, scope, tokens, oauth_client_id=oauth_client_id)
        return tokens

    def _get_auth_response(
        self, scope: str, tokens: dict[str, Any], user: User, *, oauth_client_id: str | None = None
    ) -> AuthorizationResponse:
        user_dto = UserDTO.model_validate(user)
        if oauth_client_id is not None:
            fields = {"id", "created_at", "updated_at"}
            if "email" in scope.split():
                fields.update({"email", "is_verified"})
            if "name" in scope.split():
                fields.update({"first_name", "last_name"})
            user_dto = UserDTO.model_validate(user_dto.model_dump(include=fields))
        payload = self._get_payload_response(tokens)
        token = self._get_token_response(scope, tokens)
        return AuthorizationResponse(user=user_dto, payload=payload, token=token)

    @staticmethod
    def _check_scope(user: User, scope: str) -> None:
        if "admin" in scope and not user.is_superuser:
            raise NoPermissionError

    @staticmethod
    def _get_payload_response(tokens: dict[str, Any]) -> PayloadResponse:
        return PayloadResponse(
            access_token=tokens["access"]["payload"],
            id_token=tokens["id"]["payload"],
            refresh_token=tokens["refresh"]["payload"],
        )

    def _get_token_response(self, scope: str, tokens: dict[str, Any]) -> TokenResponse:
        token_id = str(uuid())
        expires_in = self.token_backend.get_lifetime("access")
        return TokenResponse(
            token_id=token_id,
            expires_in=expires_in,
            scope=scope,
            access_token=tokens["access"]["token"],
            id_token=tokens["id"]["token"],
            refresh_token=tokens["refresh"]["token"],
        )

    def _issue_at(
        self, user: User, scope: str, tokens: dict[str, dict[str, Any]], *, oauth_client_id: str | None = None
    ) -> None:
        schema = JWTPayload(sub=str(user.id), scope=scope, oauth_client_id=oauth_client_id)
        token, payload = self.token_backend.create("access", schema, issuer=self.server_url)
        tokens["access"]["is_issued"] = True
        tokens["access"]["token"] = token
        tokens["access"]["payload"] = payload

    def _issue_rt(
        self, user: User, scope: str, tokens: dict[str, dict[str, Any]], *, oauth_client_id: str | None = None
    ) -> None:
        schema = JWTPayload(sub=str(user.id), scope=scope, oauth_client_id=oauth_client_id)
        token, payload = self.token_backend.create("refresh", schema, issuer=self.server_url)
        tokens["refresh"]["is_issued"] = True
        tokens["refresh"]["token"] = token
        tokens["refresh"]["payload"] = payload

    def _issue_it(
        self, user: User, scope: str, tokens: dict[str, dict[str, Any]], *, oauth_client_id: str | None = None
    ) -> None:
        scopes = scope.split()
        schema = JWTPayload(
            sub=str(user.id),
            aud=oauth_client_id or self.server_url,
            name=user.display_name if "name" in scopes else None,
            given_name=user.first_name if "name" in scopes else None,
            family_name=user.last_name if "name" in scopes else None,
            email=user.email if "email" in scopes else None,
            email_verified=user.is_verified if "email" in scopes else None,
        )
        token, payload = self.token_backend.create("id", schema, issuer=self.server_url)
        tokens["id"]["is_issued"] = True
        tokens["id"]["token"] = token
        tokens["id"]["payload"] = payload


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
        if consent.code_challenge is not None:
            if consent.code_challenge_method != "S256" or not re.fullmatch(
                r"[A-Za-z0-9_-]{43}", consent.code_challenge
            ):
                raise InvalidConsentError
        elif consent.code_challenge_method is not None:
            raise InvalidConsentError
        app = await self.validate_client(consent.client_id)
        app.verify_redirect_uri(consent.redirect_uri)
        return consent

    async def approve_consent(self, consent: OAuth2ConsentRequest, user: User) -> str:
        code = secrets.token_urlsafe(32)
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
        challenge = record["code_challenge"]
        if challenge:
            if not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", form.code_verifier):
                raise InvalidAuthorizationCodeError
            actual = (
                base64.urlsafe_b64encode(hashlib.sha256(form.code_verifier.encode()).digest()).rstrip(b"=").decode()
            )
            if not secrets.compare_digest(challenge, actual):
                raise InvalidAuthorizationCodeError
        elif form.code_verifier:
            raise InvalidAuthorizationCodeError
        user = await self.uow.users.get(UUIDv7(record["user_id"]))
        return self.grant(user, record["scope"], oauth_client_id=form.client_id)


class RefreshTokenGrant(Grant):
    async def authorize(
        self,
        form: OAuth2RefreshTokenRequest,
    ) -> AuthorizationResponse:
        await self.authenticate_client(form.client_id, form.client_secret)
        try:
            content = self.token_backend.validate("refresh", form.refresh_token, issuer=self.server_url)
        except JWTError as e:
            raise InvalidTokenError from e
        assert content.scope is not None
        user = await self.uow.users.get(UUIDv7(content.sub))
        if content.oauth_client_id is not None and content.oauth_client_id != form.client_id:
            raise InvalidTokenError
        return self.grant(user, content.scope, oauth_client_id=content.oauth_client_id)


class ClientCredentialsGrant(Grant):
    async def authorize_token(self, form: OAuth2ClientCredentialsRequest) -> TokenResponse:
        app = await self.authenticate_client(form.client_id, form.client_secret)
        self._check_app_scope(app, form.scope)
        tokens = await self._issue_app_tokens(app, form.scope)
        return self._get_token_response(form.scope, tokens)

    async def authorize(self, form: OAuth2ClientCredentialsRequest) -> AuthorizationResponse:
        app = await self.authenticate_client(form.client_id, form.client_secret)
        self._check_app_scope(app, form.scope)
        tokens = await self._issue_app_tokens(app, form.scope)
        return self._get_app_auth_response(form.scope, tokens, app)

    @staticmethod
    def _check_app_scope(app: ClientSnapshot, scope: str) -> None:
        pass

    async def _issue_app_tokens(self, app: ClientSnapshot, scope: str) -> dict[str, dict[str, Any]]:
        tokens: dict[str, Any] = {
            token_type: {"is_issued": False, "token": None, "payload": None}
            for token_type in ["access", "refresh", "id"]
        }
        schema = JWTPayload(sub=str(app.id), scope=scope)
        token, payload = await self.token_backend.create_async("access", schema, issuer=self.server_url)
        tokens["access"]["is_issued"] = True
        tokens["access"]["token"] = token
        tokens["access"]["payload"] = payload
        return tokens

    def _get_app_auth_response(self, scope: str, tokens: dict[str, Any], app: ClientSnapshot) -> AuthorizationResponse:
        app_dto = AppDTO.model_validate(app)
        payload = self._get_payload_response(tokens)
        token = self._get_token_response(scope, tokens)
        return AuthorizationResponse(app=app_dto, payload=payload, token=token, sub_type=SubscriberType.app)
