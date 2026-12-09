import json
from abc import abstractmethod
from typing import Any

from fastid.apps.exceptions import InvalidAuthorizationCodeError
from fastid.apps.schemas import ClientSnapshot
from fastid.auth.client_resolver import OAuthClientResolver
from fastid.auth.exceptions import (
    EmailNotFoundError,
    InvalidConsentError,
    InvalidScopeError,
    InvalidTokenError,
    NotSupportedGrantError,
    NotSupportedResponseTypeError,
)
from fastid.auth.models import User
from fastid.auth.rbac_service import RBACService
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import (
    AuthorizationResponse,
    OAuth2AuthorizationCodeRequest,
    OAuth2Callback,
    OAuth2ClientCredentialsRequest,
    OAuth2ConsentRequest,
    OAuth2Grant,
    OAuth2PasswordRequest,
    OAuth2RefreshTokenRequest,
    TokenResponse,
)
from fastid.auth.utils import (
    build_app_auth_response,
    build_token_response,
    build_user_auth_response,
    check_user_scope,
)
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.base import UseCase
from fastid.core.dependencies import ServerURLDep
from fastid.core.schemas import BaseModel
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.security.crypto import generate_secret_token
from fastid.security.exceptions import InvalidPKCEChallengeError, InvalidPKCEVerifierError, JWTError
from fastid.security.jwt import jwt_backend
from fastid.security.pkce import validate_pkce_challenge, verify_pkce_verifier
from fastid.security.schemas import UserTokenClaims
from fastid.settings.utils import runtime_settings


class Grant(UseCase):
    """Base OAuth2 grant coordinating client authentication and token issuance."""

    def __init__(self, uow: UOWDep, cache: CacheDep, server_url: ServerURLDep) -> None:
        self.uow = uow
        self.cache = cache
        self.server_url = server_url
        self.token_backend = jwt_backend
        self.client_resolver = OAuthClientResolver(uow, cache)

    @abstractmethod
    async def authorize(self, form: Any) -> AuthorizationResponse: ...

    async def validate_client(self, client_id: str) -> ClientSnapshot:
        return await self.client_resolver.validate_client(client_id)

    async def authenticate_client(self, client_id: str, client_secret: str) -> ClientSnapshot:
        return await self.client_resolver.authenticate_client(client_id, client_secret)

    def grant(
        self,
        user: User,
        scope: str,
        *,
        oauth_client_id: str | None = None,
        roles: tuple[str, ...] = (),
        permissions: tuple[str, ...] = (),
    ) -> AuthorizationResponse:
        check_user_scope(user, scope)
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
                roles=roles,
                permissions=permissions,
            ),
        )
        return build_user_auth_response(user, bundle, scope, oauth_client_id=oauth_client_id)

    async def grant_with_rbac(
        self,
        user: User,
        scope: str,
        *,
        oauth_client_id: str | None = None,
        app_id: Any = None,
    ) -> AuthorizationResponse:
        access = await RBACService(self.uow).get_user_access(user.id, app_id=app_id)
        return self.grant(
            user,
            scope,
            oauth_client_id=oauth_client_id,
            roles=tuple(access.roles),
            permissions=tuple(access.permissions),
        )


class PasswordGrant(Grant):
    async def authorize(self, form: OAuth2PasswordRequest) -> AuthorizationResponse:
        user = await self._find_by_email(form.username)
        await user.verify_password(form.password)
        oauth_client_id: str | None = None
        app_id = None
        if form.client_id:
            app = await self.authenticate_client(form.client_id, form.client_secret)
            oauth_client_id = form.client_id
            app_id = app.id
        return await self.grant_with_rbac(user, form.scope, oauth_client_id=oauth_client_id, app_id=app_id)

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
        app = await self.authenticate_client(form.client_id, form.client_secret)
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
        return await self.grant_with_rbac(user, record["scope"], oauth_client_id=form.client_id, app_id=app.id)


class RefreshTokenGrant(Grant):
    async def authorize(
        self,
        form: OAuth2RefreshTokenRequest,
    ) -> AuthorizationResponse:
        app = await self.authenticate_client(form.client_id, form.client_secret)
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
        return await self.grant_with_rbac(
            user,
            content.scope,
            oauth_client_id=content.oauth_client_id,
            app_id=app.id if content.oauth_client_id is not None else None,
        )


class ClientCredentialsGrant(Grant):
    async def authorize_token(self, form: OAuth2ClientCredentialsRequest) -> TokenResponse:
        app = await self.authenticate_client(form.client_id, form.client_secret)
        bundle = await self.token_backend.issue_app_bundle(app.id, scope=form.scope, issuer=self.server_url)
        return build_token_response(bundle)

    async def authorize(self, form: OAuth2ClientCredentialsRequest) -> AuthorizationResponse:
        app = await self.authenticate_client(form.client_id, form.client_secret)
        bundle = await self.token_backend.issue_app_bundle(app.id, scope=form.scope, issuer=self.server_url)
        return build_app_auth_response(app, bundle)


GRANT_REGISTRY: dict[
    OAuth2Grant,
    tuple[type[Grant], type[BaseModel]],
] = {
    OAuth2Grant.password: (PasswordGrant, OAuth2PasswordRequest),
    OAuth2Grant.authorization_code: (AuthorizationCodeGrant, OAuth2AuthorizationCodeRequest),
    OAuth2Grant.refresh_token: (RefreshTokenGrant, OAuth2RefreshTokenRequest),
    OAuth2Grant.client_credentials: (ClientCredentialsGrant, OAuth2ClientCredentialsRequest),
}


def resolve_grant(
    grant_type: OAuth2Grant,
    uow: UOWDep,
    cache: CacheDep,
    server_url: ServerURLDep,
) -> tuple[Grant, type[BaseModel]]:
    entry = GRANT_REGISTRY.get(grant_type)
    if entry is None:
        raise NotSupportedGrantError
    grant_cls, request_cls = entry
    return grant_cls(uow, cache, server_url), request_cls
