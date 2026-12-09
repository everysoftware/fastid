from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, ClassVar

import jwt

from fastid.integrations.base.oauth import OAuth2Client
from fastid.integrations.constants import MAX_SUCCESS_CODE, MIN_SUCCESS_CODE
from fastid.integrations.exceptions import DiscoveryError, TokenError, UserinfoError
from fastid.integrations.schemas import OIDCUserinfoClaims, UserinfoResponse
from fastid.integrations.utils import apply_field_mapping

if TYPE_CHECKING:
    from fastid.auth.schemas import OpenID


class BaseOIDCClient(OAuth2Client):
    """Base OpenID Connect client with JWKS verification, ID-token userinfo fallback, and Pydantic claim parsing."""

    default_use_pkce: ClassVar[bool] = True
    supported_algorithms: ClassVar[tuple[str, ...]] = ("RS256", "ES256", "EdDSA", "ES256K")
    jwks_cache_ttl: ClassVar[float] = 300.0
    _jwks_cache: ClassVar[dict[str, tuple[jwt.PyJWKSet, float]]] = {}

    @classmethod
    def clear_jwks_cache(cls) -> None:
        """Clear the in-process JWKS cache."""
        cls._jwks_cache.clear()

    async def fetch_jwks(self, jwks_uri: str) -> jwt.PyJWKSet:
        """Fetch and parse the provider's JWKS document asynchronously."""
        response = await self.client.get(jwks_uri)
        if response.status_code < MIN_SUCCESS_CODE or response.status_code > MAX_SUCCESS_CODE:
            msg = "Fetching OIDC JWKS failed: %s"
            raise UserinfoError(msg, response.text)
        try:
            payload = response.json()
            jwk_set = jwt.PyJWKSet.from_dict(payload)
        except Exception as e:
            msg = "Invalid OIDC JWKS payload"
            raise UserinfoError(msg) from e
        if not jwk_set.keys:
            msg = "OIDC JWKS contains no keys"
            raise UserinfoError(msg)
        return jwk_set

    async def verify_id_token(self, id_token: str, *, default_issuer: str | None = None) -> dict[str, Any]:
        """Verify an OIDC ID token signature, issuer, audience, and expiration using JWKS."""
        try:
            header = jwt.get_unverified_header(id_token)
        except jwt.InvalidTokenError as e:
            msg = "Invalid OIDC ID token header"
            raise TokenError(msg) from e

        discovery_algs = self.discovery.id_token_signing_alg_values_supported
        allowed_algs = [
            alg
            for alg in (discovery_algs if discovery_algs is not None else self.supported_algorithms)
            if alg in self.supported_algorithms
        ]
        alg = header.get("alg")
        if not isinstance(alg, str) or alg not in allowed_algs:
            msg = f"Unsupported OIDC ID token algorithm: {alg}"
            raise TokenError(msg)

        kid = header.get("kid")
        jwk_set = await self._get_jwks()
        signing_key = self._select_jwk(jwk_set, kid=kid, alg=alg)
        if signing_key is None and kid is not None:
            jwk_set = await self._get_jwks(force_refresh=True)
            signing_key = self._select_jwk(jwk_set, kid=kid, alg=alg)
        if signing_key is None:
            msg = "No matching JWK found for OIDC ID token"
            raise TokenError(msg)

        expected_issuer = self.discovery.issuer or default_issuer
        if not expected_issuer:
            msg = "OIDC issuer is not configured for ID token verification"
            raise DiscoveryError(msg)

        try:
            claims: dict[str, Any] = jwt.decode(
                id_token,
                signing_key,
                algorithms=[alg],
                issuer=expected_issuer,
                audience=self.client_id,
                options={"require": ["exp", "iss", "aud"]},
            )
        except jwt.InvalidTokenError as e:
            msg = "Invalid OIDC ID token"
            raise TokenError(msg) from e

        if claims.get("sub") in (None, "") and claims.get("id") in (None, ""):
            msg = "OIDC ID token is missing subject identifier"
            raise TokenError(msg)
        return claims

    async def userinfo(self) -> UserinfoResponse:
        """Fetch userinfo from userinfo_endpoint, or verify id_token when userinfo_endpoint is absent."""
        if self.discovery.userinfo_endpoint:
            return await super().userinfo()

        id_token = self.token.id_token
        if not id_token:
            msg = "ID token is missing and userinfo_endpoint is not configured"
            raise TokenError(msg)
        claims = await self.verify_id_token(id_token, default_issuer=self._default_issuer())
        userinfo = await self.convert_userinfo(claims)
        return UserinfoResponse(userinfo=userinfo, userinfo_raw=claims)

    async def convert_userinfo(self, response: dict[str, Any]) -> OpenID:
        """Convert OIDC / OAuth2 claims (with optional custom dot-path mapping) into an OpenID object."""
        mapped = apply_field_mapping(response, self.userinfo_mapping)
        claims = OIDCUserinfoClaims.model_validate(mapped)
        fallback_prefix = self.meta.title or self.meta.name or "User"
        return claims.to_open_id(fallback_prefix=fallback_prefix)

    def _default_issuer(self) -> str | None:
        return self.meta.discovery.issuer if self.meta.discovery is not None else None

    async def _get_jwks(self, *, force_refresh: bool = False) -> jwt.PyJWKSet:
        jwks_uri = self.discovery.jwks_uri
        if not jwks_uri:
            msg = "JWKS URI is not configured for OIDC provider"
            raise DiscoveryError(msg)

        now = time.monotonic()
        if not force_refresh and jwks_uri in self._jwks_cache:
            jwk_set, expires_at = self._jwks_cache[jwks_uri]
            if now < expires_at:
                return jwk_set

        jwk_set = await self.fetch_jwks(jwks_uri)
        self._jwks_cache[jwks_uri] = (jwk_set, now + self.jwks_cache_ttl)
        return jwk_set

    @staticmethod
    def _select_jwk(jwk_set: jwt.PyJWKSet, *, kid: Any, alg: str) -> jwt.PyJWK | None:
        if kid is not None:
            if not isinstance(kid, str) or not kid:
                return None
            try:
                return jwk_set[kid]
            except KeyError:
                return None

        matching = [key for key in jwk_set.keys if key.algorithm_name in (None, alg)]
        if len(matching) == 1:
            return matching[0]
        if len(jwk_set.keys) == 1:
            return jwk_set.keys[0]
        return None
