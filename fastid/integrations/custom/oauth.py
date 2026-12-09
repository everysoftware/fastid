from __future__ import annotations

import time
from typing import TYPE_CHECKING, ClassVar

if TYPE_CHECKING:
    from collections.abc import Sequence

from fastid.auth.schemas import DiscoveryDocument, ProviderMeta
from fastid.integrations.base.oidc import BaseOIDCClient
from fastid.integrations.constants import MAX_SUCCESS_CODE, MIN_SUCCESS_CODE
from fastid.integrations.exceptions import DiscoveryError
from fastid.integrations.utils import validate_safe_url
from fastid.oauth.constants import DEFAULT_CUSTOM_SCOPES

WELL_KNOWN_SUFFIX = "/.well-known/openid-configuration"


class GenericOIDCClient(BaseOIDCClient):
    """Generic configurable OAuth2 / OIDC client supporting discovery, explicit endpoints, and field mapping."""

    default_use_pkce: ClassVar[bool] = True
    discovery_cache_ttl: ClassVar[float] = 300.0
    _discovery_cache: ClassVar[dict[str, tuple[DiscoveryDocument, float]]] = {}

    def __init__(  # noqa: PLR0913
        self,
        name: str,
        title: str,
        client_id: str,
        client_secret: str,
        redirect_uri: str | None = None,
        *,
        issuer_url: str | None = None,
        authorization_url: str | None = None,
        token_url: str | None = None,
        userinfo_url: str | None = None,
        jwks_uri: str | None = None,
        scope: Sequence[str] | None = None,
        use_pkce: bool = True,
        token_mapping: dict[str, str] | None = None,
        userinfo_mapping: dict[str, str] | None = None,
    ) -> None:
        safe_issuer = validate_safe_url(issuer_url, field_label="Issuer URL")
        safe_auth = validate_safe_url(authorization_url, field_label="Authorization URL")
        safe_token = validate_safe_url(token_url, field_label="Token URL")
        safe_userinfo = validate_safe_url(userinfo_url, field_label="Userinfo URL")
        safe_jwks = validate_safe_url(jwks_uri, field_label="JWKS URI")

        self._base_issuer: str | None = None
        discovery_url: str | None = None
        if safe_issuer is not None:
            if safe_issuer.endswith(WELL_KNOWN_SUFFIX):
                discovery_url = safe_issuer
                self._base_issuer = safe_issuer.removesuffix(WELL_KNOWN_SUFFIX)
            else:
                self._base_issuer = safe_issuer.rstrip("/")
                discovery_url = f"{self._base_issuer}{WELL_KNOWN_SUFFIX}"

        self._explicit_endpoints = {
            "issuer": self._base_issuer,
            "authorization_endpoint": safe_auth,
            "token_endpoint": safe_token,
            "userinfo_endpoint": safe_userinfo,
            "jwks_uri": safe_jwks,
        }

        has_manual_core = bool(safe_auth and safe_token and (safe_userinfo or safe_jwks))
        initial_discovery: DiscoveryDocument | None = None
        if has_manual_core:
            initial_discovery = DiscoveryDocument(
                issuer=self._base_issuer,
                authorization_endpoint=safe_auth,
                token_endpoint=safe_token,
                userinfo_endpoint=safe_userinfo,
                jwks_uri=safe_jwks,
            )
        elif discovery_url is None:
            msg = "Either issuer_url or explicit authorization/token/userinfo endpoints must be configured."
            raise DiscoveryError(msg)

        resolved_scope = list(scope) if scope else DEFAULT_CUSTOM_SCOPES.split()
        meta = ProviderMeta(
            name=name,
            title=title,
            discovery_url=discovery_url,
            discovery=initial_discovery,
            scope=resolved_scope,
            use_state=True,
        )
        super().__init__(
            client_id=client_id,
            client_secret=client_secret,
            redirect_uri=redirect_uri,
            scope=resolved_scope,
            meta=meta,
            use_pkce=use_pkce,
            token_mapping=token_mapping,
            userinfo_mapping=userinfo_mapping,
        )

    @classmethod
    def clear_discovery_cache(cls) -> None:
        """Clear the in-process OIDC discovery cache."""
        cls._discovery_cache.clear()

    @classmethod
    def clear_caches(cls) -> None:
        """Clear both OIDC discovery and JWKS caches."""
        cls.clear_discovery_cache()
        cls.clear_jwks_cache()

    async def discover(self) -> DiscoveryDocument:
        """Fetch and validate the provider's OIDC discovery document with TTL caching."""
        if not self.discovery_url:
            msg = "OIDC discovery URL is not configured."
            raise DiscoveryError(msg)

        now = time.monotonic()
        cached = self._discovery_cache.get(self.discovery_url)
        if cached is not None and now < cached[1]:
            discovered = cached[0].model_copy(deep=True)
        else:
            response = await self.client.get(self.discovery_url)
            if response.status_code < MIN_SUCCESS_CODE or response.status_code > MAX_SUCCESS_CODE:
                msg = "OIDC discovery failed with status %s"
                raise DiscoveryError(msg, response.status_code)
            try:
                discovered = DiscoveryDocument.model_validate(response.json())
            except Exception as e:
                msg = "Invalid OIDC discovery document"
                raise DiscoveryError(msg) from e

            validate_safe_url(discovered.authorization_endpoint, field_label="Discovered authorization_endpoint")
            validate_safe_url(discovered.token_endpoint, field_label="Discovered token_endpoint")
            validate_safe_url(discovered.userinfo_endpoint, field_label="Discovered userinfo_endpoint")
            validate_safe_url(discovered.jwks_uri, field_label="Discovered jwks_uri")
            self._discovery_cache[self.discovery_url] = (
                discovered.model_copy(deep=True),
                now + self.discovery_cache_ttl,
            )

        merged = discovered.model_copy(
            update={key: val for key, val in self._explicit_endpoints.items() if val is not None}
        )
        if not merged.authorization_endpoint or not merged.token_endpoint:
            msg = "OIDC discovery document is missing authorization_endpoint or token_endpoint"
            raise DiscoveryError(msg)
        return merged

    def _default_issuer(self) -> str | None:
        return self._base_issuer

    def _uses_client_secret(self) -> bool:
        return bool(self.client_secret)
