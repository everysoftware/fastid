from typing import Any

from fastid.auth.schemas import OpenID, ProviderMeta
from fastid.integrations.base.oidc import BaseOIDCClient
from fastid.integrations.exceptions import IntegrationError


class GoogleSSO(BaseOIDCClient):
    default_use_pkce = False
    default_meta = ProviderMeta(
        name="google", title="Google", server_url="https://accounts.google.com", scope=["openid", "email", "profile"]
    )

    async def convert_userinfo(
        self,
        response: dict[str, Any],
    ) -> OpenID:
        if not response.get("email_verified"):
            msg = f"User {response.get('email')} is not verified with Google"
            raise IntegrationError(msg)
        return await super().convert_userinfo(response)
