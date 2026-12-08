from __future__ import annotations

from typing import Any

from fastid.auth.schemas import DiscoveryDocument, OpenID, ProviderMeta
from fastid.integrations.base.oidc import BaseOIDCClient
from fastid.integrations.exceptions import TokenError, UserinfoError
from fastid.integrations.schemas import UserinfoResponse


class TelegramSSO(BaseOIDCClient):
    """Telegram OpenID Connect (OIDC) client using Authorization Code + PKCE and JWKS verification."""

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

    async def verify_id_token(self, id_token: str, *, default_issuer: str | None = None) -> dict[str, Any]:
        """Verify Telegram ID token signature, issuer, audience, and expiration using JWKS."""
        return await super().verify_id_token(id_token, default_issuer=default_issuer or "https://oauth.telegram.org")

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
