from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any

import anyio.to_thread
import jwt
from jwt import InvalidTokenError as JWTInvalidTokenError

from fastid.database.utils import new_id
from fastid.security.exceptions import InvalidTokenTypeError, TokenError
from fastid.security.schemas import (
    IssuedToken,
    JWTConfig,
    JWTPayload,
    TokenBundle,
    TokenType,
    UserTokenClaims,
    VerifyTokenClaims,
)

if TYPE_CHECKING:
    from collections.abc import Callable, MutableMapping, Sequence
    from uuid import UUID


class JWTManager:  # pragma: nocover
    def __init__(
        self,
        *config: JWTConfig,
        ttl_resolver: Callable[[str], datetime.timedelta | None] | None = None,
    ) -> None:
        self.config: MutableMapping[str, JWTConfig] = {t.type: t for t in config}
        self._ttl_resolver = ttl_resolver

    def issue_access_token(  # noqa: PLR0913
        self,
        sub: str | UUID,
        *,
        issuer: str | None = None,
        scope: str | None = None,
        oauth_client_id: str | None = None,
        roles: Sequence[str] | None = None,
        permissions: Sequence[str] | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> IssuedToken:
        payload = JWTPayload(
            sub=str(sub),
            scope=scope,
            oauth_client_id=oauth_client_id,
            roles=list(roles) if roles else None,
            permissions=list(permissions) if permissions else None,
        )
        token, claims = self.create(TokenType.access, payload, issuer=issuer, expires_in=expires_in)
        return IssuedToken(
            token=token,
            claims=claims,
            token_type=TokenType.access,
            expires_in=self._ttl_seconds(TokenType.access, expires_in),
        )

    async def issue_access_token_async(
        self,
        sub: str | UUID,
        *,
        issuer: str | None = None,
        scope: str | None = None,
        oauth_client_id: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> IssuedToken:
        payload = JWTPayload(sub=str(sub), scope=scope, oauth_client_id=oauth_client_id)
        token, claims = await self.create_async(TokenType.access, payload, issuer=issuer, expires_in=expires_in)
        return IssuedToken(
            token=token,
            claims=claims,
            token_type=TokenType.access,
            expires_in=self._ttl_seconds(TokenType.access, expires_in),
        )

    def issue_refresh_token(
        self,
        sub: str | UUID,
        *,
        issuer: str | None = None,
        scope: str | None = None,
        oauth_client_id: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> IssuedToken:
        payload = JWTPayload(sub=str(sub), scope=scope, oauth_client_id=oauth_client_id)
        token, claims = self.create(TokenType.refresh, payload, issuer=issuer, expires_in=expires_in)
        return IssuedToken(
            token=token,
            claims=claims,
            token_type=TokenType.refresh,
            expires_in=self._ttl_seconds(TokenType.refresh, expires_in),
        )

    def issue_id_token(
        self,
        sub: str | UUID,
        *,
        aud: str,
        issuer: str | None = None,
        user_claims: UserTokenClaims | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> IssuedToken:
        profile = user_claims or UserTokenClaims()
        payload = JWTPayload(
            sub=str(sub),
            aud=aud,
            name=profile.name,
            given_name=profile.given_name,
            family_name=profile.family_name,
            email=profile.email,
            email_verified=profile.email_verified,
        )
        token, claims = self.create(TokenType.id, payload, issuer=issuer, expires_in=expires_in)
        return IssuedToken(
            token=token,
            claims=claims,
            token_type=TokenType.id,
            expires_in=self._ttl_seconds(TokenType.id, expires_in),
        )

    def issue_verify_token(
        self,
        sub: str | UUID,
        verify_claims: VerifyTokenClaims,
        *,
        issuer: str | None = None,
        audience: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> IssuedToken:
        payload = JWTPayload(
            sub=str(sub),
            jti=verify_claims.jti,
            action=verify_claims.action,
            contact=verify_claims.contact,
            aud=audience if audience is not None else issuer,
        )
        token, claims = self.create(TokenType.verify, payload, issuer=issuer, expires_in=expires_in)
        return IssuedToken(
            token=token,
            claims=claims,
            token_type=TokenType.verify,
            expires_in=self._ttl_seconds(TokenType.verify, expires_in),
        )

    def issue_user_bundle(
        self,
        sub: str | UUID,
        *,
        scope: str,
        issuer: str | None = None,
        oauth_client_id: str | None = None,
        user_claims: UserTokenClaims | None = None,
    ) -> TokenBundle:
        scopes = scope.split()
        profile = user_claims or UserTokenClaims()
        access = self.issue_access_token(
            sub,
            issuer=issuer,
            scope=scope,
            oauth_client_id=oauth_client_id,
            roles=profile.roles or None,
            permissions=profile.permissions or None,
        )
        refresh = (
            self.issue_refresh_token(sub, issuer=issuer, scope=scope, oauth_client_id=oauth_client_id)
            if "offline_access" in scopes
            else None
        )
        id_token = (
            self.issue_id_token(
                sub,
                aud=oauth_client_id or issuer or "",
                issuer=issuer,
                user_claims=UserTokenClaims(
                    name=profile.name if "name" in scopes else None,
                    given_name=profile.given_name if "name" in scopes else None,
                    family_name=profile.family_name if "name" in scopes else None,
                    email=profile.email if "email" in scopes else None,
                    email_verified=profile.email_verified if "email" in scopes else None,
                ),
            )
            if "openid" in scopes
            else None
        )
        return TokenBundle(
            access=access,
            refresh=refresh,
            id_token=id_token,
            scope=scope,
            token_id=str(new_id()),
        )

    async def issue_app_bundle(
        self,
        sub: str | UUID,
        *,
        scope: str,
        issuer: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> TokenBundle:
        access = await self.issue_access_token_async(sub, issuer=issuer, scope=scope, expires_in=expires_in)
        return TokenBundle(access=access, scope=scope, token_id=str(new_id()))

    def validate_access_token(
        self,
        token: str,
        *,
        issuer: str | None = None,
        audience: str | Sequence[str] | None = None,
    ) -> JWTPayload:
        return self.validate(TokenType.access, token, issuer=issuer, audience=audience)

    def validate_refresh_token(
        self,
        token: str,
        *,
        issuer: str | None = None,
        audience: str | Sequence[str] | None = None,
    ) -> JWTPayload:
        return self.validate(TokenType.refresh, token, issuer=issuer, audience=audience)

    def validate_verify_token(
        self,
        token: str,
        *,
        issuer: str | None = None,
        audience: str | Sequence[str] | None = None,
    ) -> JWTPayload:
        return self.validate(TokenType.verify, token, issuer=issuer, audience=audience)

    async def create_async(
        self,
        token_type: str,
        payload: JWTPayload,
        *,
        issuer: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> tuple[str, dict[str, Any]]:
        config, claims = self._build_claims(token_type, payload, issuer=issuer, expires_in=expires_in)
        assert config.private_key is not None
        if config.algorithm.startswith("HS"):
            # HMAC signing is a small CPU operation; avoiding a worker-thread
            # handoff reduces per-token overhead on the async hot path.
            token = jwt.encode(claims, config.private_key, algorithm=config.algorithm)
        else:
            token = await anyio.to_thread.run_sync(
                jwt.encode,
                claims,
                config.private_key,
                config.algorithm,
            )
        return token, claims

    def create(
        self,
        token_type: str,
        payload: JWTPayload,
        *,
        issuer: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> tuple[str, dict[str, Any]]:
        config, claims = self._build_claims(token_type, payload, issuer=issuer, expires_in=expires_in)
        assert config.private_key is not None
        token = jwt.encode(
            claims,
            config.private_key,
            algorithm=config.algorithm,
        )
        return token, claims

    def validate(
        self,
        token_type: str,
        token: str,
        *,
        issuer: str | None = None,
        audience: str | Sequence[str] | None = None,
    ) -> JWTPayload:
        config = self.config[token_type]
        assert config.public_key is not None
        try:
            decoded = jwt.decode(
                token,
                config.public_key,
                algorithms=[config.algorithm],
                issuer=issuer if issuer is not None else config.issuer,
                audience=audience,
            )
        except JWTInvalidTokenError as e:
            raise TokenError from e
        if decoded["typ"] != token_type:
            raise InvalidTokenTypeError
        return JWTPayload.model_validate(decoded)

    def get_lifetime(self, token_type: str) -> int | None:
        return self._ttl_seconds(token_type, None)

    def _build_claims(
        self,
        token_type: str,
        payload: JWTPayload,
        *,
        issuer: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> tuple[JWTConfig, dict[str, Any]]:
        config = self.config[token_type]
        now = datetime.datetime.now(datetime.UTC)
        claims = dict(
            typ=str(token_type),
            iat=now,
            **payload.model_dump(exclude_none=True),
        )
        resolved_issuer = issuer if issuer is not None else config.issuer
        if resolved_issuer is not None:
            claims["iss"] = resolved_issuer
        resolved_ttl = self._resolve_ttl(token_type, expires_in)
        if resolved_ttl is not None:
            claims["exp"] = now + resolved_ttl
        return config, claims

    def _resolve_ttl(self, token_type: str, expires_in: datetime.timedelta | None) -> datetime.timedelta | None:
        if expires_in is not None:
            return expires_in
        if self._ttl_resolver is not None:
            resolved = self._ttl_resolver(str(token_type))
            if resolved is not None:
                return resolved
        return self.config[str(token_type)].expires_in

    def _ttl_seconds(self, token_type: str, expires_in: datetime.timedelta | None) -> int | None:
        resolved = self._resolve_ttl(token_type, expires_in)
        if resolved is None:
            return None
        return int(resolved.total_seconds())
