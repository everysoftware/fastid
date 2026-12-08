from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Any

import anyio.to_thread
import jwt
from jwt import InvalidTokenError as JWTInvalidTokenError

from fastid.security.exceptions import InvalidTokenTypeError, TokenError
from fastid.security.schemas import JWTConfig, JWTPayload

if TYPE_CHECKING:
    from collections.abc import Callable, MutableMapping, Sequence


class JWTManager:  # pragma: nocover
    def __init__(
        self,
        *config: JWTConfig,
        ttl_resolver: Callable[[str], datetime.timedelta | None] | None = None,
    ) -> None:
        self.config: MutableMapping[str, JWTConfig] = {t.type: t for t in config}
        self._ttl_resolver = ttl_resolver

    def _resolve_ttl(self, token_type: str, expires_in: datetime.timedelta | None) -> datetime.timedelta | None:
        if expires_in is not None:
            return expires_in
        if self._ttl_resolver is not None:
            resolved = self._ttl_resolver(token_type)
            if resolved is not None:
                return resolved
        return self.config[token_type].expires_in

    async def create_async(
        self,
        token_type: str,
        payload: JWTPayload,
        *,
        issuer: str | None = None,
        expires_in: datetime.timedelta | None = None,
    ) -> tuple[str, dict[str, Any]]:
        config = self.config[token_type]
        now = datetime.datetime.now(datetime.UTC)
        claims = dict(
            typ=token_type,
            iat=now,
            **payload.model_dump(exclude_none=True),
        )
        resolved_issuer = issuer if issuer is not None else config.issuer
        if resolved_issuer is not None:
            claims["iss"] = resolved_issuer
        resolved_ttl = self._resolve_ttl(token_type, expires_in)
        if resolved_ttl is not None:
            claims["exp"] = now + resolved_ttl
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
        config = self.config[token_type]
        now = datetime.datetime.now(datetime.UTC)
        claims = dict(
            typ=token_type,
            iat=now,
            **payload.model_dump(exclude_none=True),
        )
        resolved_issuer = issuer if issuer is not None else config.issuer
        if resolved_issuer is not None:
            claims["iss"] = resolved_issuer
        resolved_ttl = self._resolve_ttl(token_type, expires_in)
        if resolved_ttl is not None:
            claims["exp"] = now + resolved_ttl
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
        expires_in = self._resolve_ttl(token_type, None)
        if expires_in is None:
            return None
        return int(expires_in.total_seconds())
