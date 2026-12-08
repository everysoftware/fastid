from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import AsyncClient
from starlette import status

from fastid.integrations.custom.oauth import GenericOIDCClient
from fastid.integrations.utils import generate_pkce_verifier
from fastid.oauth.dependencies import oauth_state_transport
from fastid.oauth.models import OAuthProvider
from fastid.oauth.repositories import ProviderAccountSpecification

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastid.auth.schemas import TokenResponse, UserDTO
    from fastid.database.uow import SQLAlchemyUOW


@pytest.fixture(autouse=True)
def _clear_caches() -> Iterator[None]:
    GenericOIDCClient.clear_caches()
    yield
    GenericOIDCClient.clear_caches()


async def _seed_custom_provider(
    uow: SQLAlchemyUOW,
    **overrides: Any,
) -> OAuthProvider:
    defaults: dict[str, Any] = {
        "name": "keycloak",
        "display_name": "Keycloak SSO",
        "is_custom": True,
        "enabled": True,
        "client_id": "kc-client-id",
        "client_secret": "kc-client-secret",  # pragma: allowlist secret
        "issuer_url": "https://sso.example.com/realms/main",
        "authorization_url": None,
        "token_url": None,
        "userinfo_url": None,
        "jwks_uri": None,
        "scopes": "openid email profile",
        "use_pkce": True,
        "icon_url": "https://sso.example.com/icon.svg",
        "button_color": "#6366f1",
    }
    defaults.update(overrides)
    provider = OAuthProvider(**defaults)
    await uow.oauth_providers.add(provider)
    await uow.commit()
    return provider


async def test_custom_oauth_login_and_callback_via_discovery(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _seed_custom_provider(uow)

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://sso.example.com/realms/main/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": "https://sso.example.com/realms/main",
                    "authorization_endpoint": "https://sso.example.com/realms/main/auth",
                    "token_endpoint": "https://sso.example.com/realms/main/token",
                    "userinfo_endpoint": "https://sso.example.com/realms/main/userinfo",
                },
            )
        if url == "https://sso.example.com/realms/main/token":
            form = parse_qs(request.content.decode())
            assert form["code"] == ["kc-auth-code"]
            assert "code_verifier" in form
            return httpx.Response(
                200,
                json={"access_token": "kc-at", "token_type": "Bearer", "expires_in": 3600},
            )
        if url == "https://sso.example.com/realms/main/userinfo":
            return httpx.Response(
                200,
                json={
                    "sub": "kc-user-1",
                    "email": "kc.user@example.com",
                    "email_verified": True,
                    "given_name": "Clara",
                    "family_name": "Kent",
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient",
        lambda: real_async_client(transport=transport),
    )

    login_res = await client.get("/oauth/login/keycloak")
    assert login_res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    params = parse_qs(urlsplit(login_res.headers["location"]).query)
    state = login_res.cookies.get(oauth_state_transport.name)
    assert state is not None
    assert params["state"] == [state]
    assert params["client_id"] == ["kc-client-id"]
    assert params["redirect_uri"] == ["http://testserver/api/v1/oauth/callback/keycloak"]
    assert params["code_challenge_method"] == ["S256"]

    client.cookies.set(oauth_state_transport.name, state)
    cb_res = await client.get(
        "/oauth/callback/keycloak",
        params={"code": "kc-auth-code", "state": state},
    )
    client.cookies.delete(oauth_state_transport.name)
    assert cb_res.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert cb_res.cookies.get("fastidaccesstoken") is not None

    account = await uow.oauth_accounts.find(ProviderAccountSpecification("keycloak", "kc-user-1"))
    created_user = await uow.users.get(account.user_id)
    assert created_user.email == "kc.user@example.com"
    assert created_user.first_name == "Clara"
    assert created_user.last_name == "Kent"
    assert created_user.is_verified is True


async def test_custom_oauth_callback_via_id_token_jwks(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    await _seed_custom_provider(
        uow,
        name="authentik",
        display_name="Authentik",
        issuer_url="https://auth.corp.example.com/application/o/fastid",
        authorization_url="https://auth.corp.example.com/application/o/authorize/",
        token_url="https://auth.corp.example.com/application/o/token/",  # noqa: S106
        userinfo_url=None,
        jwks_uri="https://auth.corp.example.com/application/o/fastid/jwks/",
    )

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk: dict[str, Any] = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "ak-key-1"
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"

    now = int(time.time())
    id_token = jwt.encode(
        {
            "iss": "https://auth.corp.example.com/application/o/fastid",
            "aud": "kc-client-id",
            "sub": "ak-user-7",
            "name": "Morgan Yu",
            "email": "morgan@example.com",
            "email_verified": True,
            "iat": now,
            "exp": now + 300,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "ak-key-1"},
    )

    state = "authentik-state-1234567890"
    expected_verifier = generate_pkce_verifier(state, "kc-client-secret")

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://auth.corp.example.com/application/o/token/":
            form = parse_qs(request.content.decode())
            assert form["code_verifier"] == [expected_verifier]
            return httpx.Response(
                200,
                json={"access_token": "ak-at", "token_type": "Bearer", "id_token": id_token},
            )
        if url == "https://auth.corp.example.com/application/o/fastid/jwks/":
            return httpx.Response(200, json={"keys": [jwk]})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient",
        lambda: real_async_client(transport=transport),
    )

    client.cookies.set(oauth_state_transport.name, state)
    cb_res = await client.get(
        "/oauth/callback/authentik",
        params={"code": "ak-code", "state": state},
    )
    client.cookies.delete(oauth_state_transport.name)
    assert cb_res.status_code == status.HTTP_307_TEMPORARY_REDIRECT

    account = await uow.oauth_accounts.find(ProviderAccountSpecification("authentik", "ak-user-7"))
    created_user = await uow.users.get(account.user_id)
    assert created_user.first_name == "Morgan"
    assert created_user.last_name == "Yu"


async def test_custom_oauth_disabled_and_unknown_providers(
    client: AsyncClient,
    uow: SQLAlchemyUOW,
) -> None:
    await _seed_custom_provider(uow, name="disabled-sso", display_name="Disabled SSO", enabled=False)

    disabled_res = await client.get("/oauth/login/disabled-sso")
    assert disabled_res.status_code == status.HTTP_400_BAD_REQUEST
    assert disabled_res.json()["type"] == "oauth_provider_disabled"

    unknown_res = await client.get("/oauth/login/does-not-exist")
    assert unknown_res.status_code == status.HTTP_400_BAD_REQUEST
    assert unknown_res.json()["type"] == "oauth_provider_not_found"


async def test_frontend_renders_enabled_custom_provider_buttons(
    frontend_client: AsyncClient,
    uow: SQLAlchemyUOW,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    await _seed_custom_provider(
        uow,
        name="gitlab-corp",
        display_name="Corp GitLab",
        enabled=True,
        icon_url="https://gitlab.example.com/logo.svg",
        button_color="#fc6d26",
    )
    await _seed_custom_provider(
        uow,
        name="hidden-sso",
        display_name="Hidden SSO",
        enabled=False,
        icon_url=None,
        button_color="#111111",
    )

    login_page = await frontend_client.get("/login")
    assert login_page.status_code == status.HTTP_200_OK
    assert "Corp GitLab" in login_page.text
    assert "/api/v1/oauth/login/gitlab-corp" in login_page.text
    assert "https://gitlab.example.com/logo.svg" in login_page.text
    assert "#fc6d26" in login_page.text
    assert "Hidden SSO" not in login_page.text

    register_page = await frontend_client.get("/register")
    assert register_page.status_code == status.HTTP_200_OK
    assert "Corp GitLab" in register_page.text
    assert "/api/v1/oauth/login/gitlab-corp" in register_page.text
    assert "Hidden SSO" not in register_page.text

    assert user_token.access_token is not None
    frontend_client.cookies.set("fastidaccesstoken", user_token.access_token)
    settings_page = await frontend_client.get("/settings")
    frontend_client.cookies.delete("fastidaccesstoken")
    assert settings_page.status_code == status.HTTP_200_OK
    assert "Corp GitLab" in settings_page.text
    assert "/api/v1/oauth/login/gitlab-corp" in settings_page.text
    assert "Hidden SSO" not in settings_page.text

    # Monogram fallback when custom provider has no icon_url.
    await _seed_custom_provider(
        uow,
        name="okta-sso",
        display_name="Okta",
        enabled=True,
        icon_url=None,
        button_color="#00297a",
    )
    login_with_monogram = await frontend_client.get("/login")
    assert login_with_monogram.status_code == status.HTTP_200_OK
    assert "fid-provider-monogram" in login_with_monogram.text
    assert "Okta" in login_with_monogram.text
