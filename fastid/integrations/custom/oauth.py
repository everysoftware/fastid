from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any, ClassVar

if TYPE_CHECKING:
    from collections.abc import Sequence

from fastid.auth.schemas import DiscoveryDocument, OpenID, ProviderMeta
from fastid.integrations.base.oidc import BaseOIDCClient
from fastid.integrations.constants import MAX_SUCCESS_CODE, MIN_SUCCESS_CODE
from fastid.integrations.exceptions import DiscoveryError, TokenError, UserinfoError
from fastid.integrations.schemas import UserinfoResponse
from fastid.oauth.constants import DEFAULT_CUSTOM_SCOPES
from fastid.oauth.exceptions import OAuthProviderValidationError
from fastid.oauth.utils import validate_provider_url

WELL_KNOWN_SUFFIX = "/.well-known/openid-configuration"


def _clean_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _validate_safe_url(raw: str | None, *, field_label: str) -> str | None:
    try:
        return validate_provider_url(raw, field_label=field_label)
    except OAuthProviderValidationError as e:
        raise DiscoveryError(str(e)) from e


class GenericOIDCClient(BaseOIDCClient):
    """Generic configurable OAuth2 / OIDC client supporting discovery and explicit endpoints."""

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
    ) -> None:
        safe_issuer = _validate_safe_url(issuer_url, field_label="Issuer URL")
        safe_auth = _validate_safe_url(authorization_url, field_label="Authorization URL")
        safe_token = _validate_safe_url(token_url, field_label="Token URL")
        safe_userinfo = _validate_safe_url(userinfo_url, field_label="Userinfo URL")
        safe_jwks = _validate_safe_url(jwks_uri, field_label="JWKS URI")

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
        )

    def _uses_client_secret(self) -> bool:
        return bool(self.client_secret)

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

            _validate_safe_url(discovered.authorization_endpoint, field_label="Discovered authorization_endpoint")
            _validate_safe_url(discovered.token_endpoint, field_label="Discovered token_endpoint")
            _validate_safe_url(discovered.userinfo_endpoint, field_label="Discovered userinfo_endpoint")
            _validate_safe_url(discovered.jwks_uri, field_label="Discovered jwks_uri")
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

    async def userinfo(self) -> UserinfoResponse:
        """Fetch userinfo from userinfo_endpoint, or verify id_token when userinfo_endpoint is absent."""
        if self.discovery.userinfo_endpoint:
            return await super().userinfo()

        id_token = self.token.id_token
        if not id_token:
            msg = "ID token is missing and userinfo_endpoint is not configured"
            raise TokenError(msg)
        claims = await self.verify_id_token(id_token, default_issuer=self._base_issuer)
        userinfo = await self.convert_userinfo(claims)
        return UserinfoResponse(userinfo=userinfo, userinfo_raw=claims)

    async def convert_userinfo(self, response: dict[str, Any]) -> OpenID:
        """Convert standard OIDC / OAuth2 userinfo claims into a FastID OpenID object."""
        raw_sub = response.get("sub")
        raw_id = response.get("id")
        raw_uid = response.get("user_id")
        subject = next((val for val in (raw_sub, raw_id, raw_uid) if val not in (None, "")), None)
        if subject is None:
            msg = "Provider userinfo is missing subject identifier"
            raise UserinfoError(msg)
        user_id = str(subject)

        email = _clean_str(response.get("email"))
        raw_ev = response.get("email_verified")
        if isinstance(raw_ev, bool):
            email_verified = raw_ev
        elif raw_ev is not None:
            email_verified = str(raw_ev).strip().lower() == "true"
        else:
            email_verified = False

        given_name = _clean_str(response.get("given_name")) or _clean_str(response.get("first_name"))
        family_name = _clean_str(response.get("family_name")) or _clean_str(response.get("last_name"))
        full_name = _clean_str(response.get("name")) or _clean_str(response.get("display_name"))
        username = (
            _clean_str(response.get("preferred_username"))
            or _clean_str(response.get("username"))
            or _clean_str(response.get("login"))
        )

        if given_name:
            first_name = given_name
            last_name = family_name
        elif full_name:
            parts = full_name.split(maxsplit=1)
            first_name = parts[0]
            last_name = family_name or (parts[1] if len(parts) > 1 else None)
        elif username:
            first_name = username
            last_name = family_name
        elif email:
            first_name = email.split("@", 1)[0]
            last_name = family_name
        else:
            prefix = self.meta.title or self.meta.name or "User"
            first_name = f"{prefix} {user_id}"
            last_name = family_name

        display_name = (
            full_name or username or (" ".join(filter(None, (first_name, last_name))) if given_name else None)
        )
        picture = (
            _clean_str(response.get("picture"))
            or _clean_str(response.get("avatar_url"))
            or _clean_str(response.get("avatar"))
        )

        return OpenID(
            id=user_id,
            email=email,
            email_verified=email_verified,
            first_name=first_name,
            last_name=last_name,
            display_name=display_name,
            picture=picture,
        )
