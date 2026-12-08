from __future__ import annotations

import time
from typing import Any, ClassVar

import jwt

from fastid.auth.schemas import DiscoveryDocument, OpenID, ProviderMeta
from fastid.integrations.base.oauth import OAuth2Client
from fastid.integrations.constants import MAX_SUCCESS_CODE, MIN_SUCCESS_CODE
from fastid.integrations.exceptions import DiscoveryError, TokenError, UserinfoError
from fastid.integrations.schemas import UserinfoResponse


class TelegramSSO(OAuth2Client):
    """Telegram OpenID Connect (OIDC) client using Authorization Code + PKCE and JWKS verification."""

    default_use_pkce = True
    supported_algorithms: ClassVar[tuple[str, ...]] = ("RS256", "ES256", "EdDSA", "ES256K")
    jwks_cache_ttl: ClassVar[float] = 300.0
    _jwks_cache: ClassVar[dict[str, tuple[jwt.PyJWKSet, float]]] = {}

    default_meta = ProviderMeta(
        name="telegram",
        title="Telegram",
        discovery_url="https://oauth.telegram.org/.well-known/openid-configuration",
        discovery=DiscoveryDocument(
            issuer="https://oauth.telegram.org",
            authorization_endpoint="https://oauth.telegram.org/auth",
            token_endpoint="https://oauth.telegram.org/token",  # noqa: S106
            jwks_uri="https://oauth.telegram.org/.well-known/jwks.json",
            response_types_supported=["code"],
            grant_types_supported=["authorization_code"],
            id_token_signing_alg_values_supported=["RS256", "ES256", "EdDSA", "ES256K"],
            scopes_supported=["openid", "phone", "profile", "telegram:bot_access", "ton:wallet"],
            claims_supported=[
                "aud",
                "preferred_username",
                "phone_number",
                "exp",
                "iat",
                "iss",
                "name",
                "picture",
                "sub",
                "ton",
            ],
        ),
        scope=["openid", "profile"],
    )

    @classmethod
    def clear_jwks_cache(cls) -> None:
        """Clear the in-process JWKS cache."""
        cls._jwks_cache.clear()

    async def fetch_jwks(self, jwks_uri: str) -> jwt.PyJWKSet:
        """Fetch and parse Telegram's JWKS document asynchronously."""
        response = await self.client.get(jwks_uri)
        if response.status_code < MIN_SUCCESS_CODE or response.status_code > MAX_SUCCESS_CODE:
            msg = "Fetching Telegram JWKS failed: %s"
            raise UserinfoError(msg, response.text)
        try:
            payload = response.json()
            jwk_set = jwt.PyJWKSet.from_dict(payload)
        except Exception as e:
            msg = "Invalid Telegram JWKS payload"
            raise UserinfoError(msg) from e
        if not jwk_set.keys:
            msg = "Telegram JWKS contains no keys"
            raise UserinfoError(msg)
        return jwk_set

    async def _get_jwks(self, *, force_refresh: bool = False) -> jwt.PyJWKSet:
        jwks_uri = self.discovery.jwks_uri
        if not jwks_uri:
            msg = "JWKS URI is not configured for Telegram OIDC"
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

    async def verify_id_token(self, id_token: str) -> dict[str, Any]:
        """Verify Telegram ID token signature, issuer, audience, and expiration using JWKS."""
        try:
            header = jwt.get_unverified_header(id_token)
        except jwt.InvalidTokenError as e:
            msg = "Invalid Telegram ID token header"
            raise TokenError(msg) from e

        discovery_algs = self.discovery.id_token_signing_alg_values_supported
        allowed_algs = [
            alg
            for alg in (discovery_algs if discovery_algs is not None else self.supported_algorithms)
            if alg in self.supported_algorithms
        ]
        alg = header.get("alg")
        if not isinstance(alg, str) or alg not in allowed_algs:
            msg = f"Unsupported Telegram ID token algorithm: {alg}"
            raise TokenError(msg)

        kid = header.get("kid")
        jwk_set = await self._get_jwks()
        signing_key = self._select_jwk(jwk_set, kid=kid, alg=alg)
        if signing_key is None and kid is not None:
            jwk_set = await self._get_jwks(force_refresh=True)
            signing_key = self._select_jwk(jwk_set, kid=kid, alg=alg)
        if signing_key is None:
            msg = "No matching JWK found for Telegram ID token"
            raise TokenError(msg)

        expected_issuer = self.discovery.issuer or "https://oauth.telegram.org"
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
            msg = "Invalid Telegram ID token"
            raise TokenError(msg) from e

        if claims.get("sub") in (None, "") and claims.get("id") in (None, ""):
            msg = "Telegram ID token is missing subject identifier"
            raise TokenError(msg)
        return claims

    async def userinfo(self) -> UserinfoResponse:
        """Extract verified OpenID user info from Telegram's OIDC ID token."""
        id_token = self.token.id_token
        if not id_token:
            msg = "ID token is missing in Telegram token response"
            raise TokenError(msg)
        claims = await self.verify_id_token(id_token)
        userinfo = await self.convert_userinfo(claims)
        return UserinfoResponse(userinfo=userinfo, userinfo_raw=claims)

    async def convert_userinfo(self, response: dict[str, Any]) -> OpenID:
        """Convert verified Telegram OIDC ID token claims into a FastID OpenID object."""
        raw_sub = response.get("sub")
        raw_id = response.get("id")
        subject = raw_sub if raw_sub not in (None, "") else raw_id
        if subject in (None, ""):
            msg = "Telegram userinfo is missing subject identifier"
            raise UserinfoError(msg)
        user_id = str(subject)

        raw_name = response.get("name")
        name = raw_name.strip() if isinstance(raw_name, str) else ""
        raw_username = response.get("preferred_username")
        username = raw_username.strip() if isinstance(raw_username, str) else ""
        given_name = response.get("given_name")
        family_name = response.get("family_name")

        if name:
            parts = name.split(maxsplit=1)
            first_name = parts[0]
            last_name = parts[1] if len(parts) > 1 else None
        elif isinstance(given_name, str) and given_name.strip():
            first_name = given_name.strip()
            last_name = family_name.strip() if isinstance(family_name, str) and family_name.strip() else None
        else:
            first_name = username or f"Telegram {user_id}"
            last_name = None

        display_name = name or username or None
        raw_picture = response.get("picture")
        picture = raw_picture.strip() if isinstance(raw_picture, str) and raw_picture.strip() else None

        return OpenID(
            id=user_id,
            email=None,
            email_verified=False,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            picture=picture,
        )
