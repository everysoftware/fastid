from __future__ import annotations

from fastid.auth.schemas import DiscoveryDocument, ProviderMeta
from fastid.integrations.base.oidc import BaseOIDCClient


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
