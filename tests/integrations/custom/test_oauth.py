from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from fastid.auth.schemas import OAuth2Callback
from fastid.integrations.custom.oauth import GenericOIDCClient
from fastid.integrations.exceptions import DiscoveryError, TokenError, UserinfoError
from fastid.integrations.utils import generate_pkce_challenge, generate_pkce_verifier
from fastid.oauth.exceptions import OAuthProviderValidationError
from fastid.oauth.utils import validate_button_color, validate_provider_slug, validate_provider_url

if TYPE_CHECKING:
    from collections.abc import Iterator

CLIENT_ID = "custom-client-id"
CLIENT_SECRET = "custom-client-secret"  # noqa: S105  # pragma: allowlist secret
REDIRECT_URI = "https://id.example.com/api/v1/oauth/callback/keycloak"
ISSUER = "https://sso.example.com/realms/main"


def _make_rsa_keypair(kid: str = "kc-rsa-1") -> tuple[rsa.RSAPrivateKey, dict[str, Any]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = kid
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    return private_key, jwk


@pytest.fixture(autouse=True)
def _clear_custom_oidc_caches() -> Iterator[None]:
    GenericOIDCClient.clear_caches()
    yield
    GenericOIDCClient.clear_caches()


async def test_generic_oidc_discovery_caching_pkce_and_userinfo(monkeypatch: pytest.MonkeyPatch) -> None:
    discovery_fetches = 0
    state = "custom-oidc-state-value-1234567890"
    expected_verifier = generate_pkce_verifier(state, CLIENT_SECRET)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal discovery_fetches
        url = str(request.url)
        if url == f"{ISSUER}/.well-known/openid-configuration":
            discovery_fetches += 1
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/protocol/openid-connect/auth",
                    "token_endpoint": f"{ISSUER}/protocol/openid-connect/token",
                    "userinfo_endpoint": f"{ISSUER}/protocol/openid-connect/userinfo",
                    "jwks_uri": f"{ISSUER}/protocol/openid-connect/certs",
                },
            )
        if url == f"{ISSUER}/protocol/openid-connect/token":
            form = parse_qs(request.content.decode())
            assert form["code"] == ["kc-code"]
            assert form["code_verifier"] == [expected_verifier]
            assert form["client_id"] == [CLIENT_ID]
            assert form["client_secret"] == [CLIENT_SECRET]
            return httpx.Response(
                200,
                json={"access_token": "kc-access-token", "token_type": "Bearer", "expires_in": 3600},
            )
        if url == f"{ISSUER}/protocol/openid-connect/userinfo":
            assert request.headers["Authorization"] == "Bearer kc-access-token"
            return httpx.Response(
                200,
                json={
                    "sub": "user-42",
                    "email": "alice@example.com",
                    "email_verified": True,
                    "given_name": "Alice",
                    "family_name": "Wonderland",
                    "name": "Alice Wonderland",
                    "picture": "https://sso.example.com/avatars/alice.png",
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient",
        lambda: real_async_client(transport=transport),
    )

    async with GenericOIDCClient(
        name="keycloak",
        title="Keycloak SSO",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        issuer_url=ISSUER,
        scope=["openid", "email", "profile"],
        use_pkce=True,
    ) as client:
        login_url = await client.login_url(state=state)
        params = parse_qs(urlparse(login_url).query)
        assert params["code_challenge"] == [generate_pkce_challenge(expected_verifier)]
        assert params["code_challenge_method"] == ["S256"]
        assert params["state"] == [state]

        res = await client.callback(OAuth2Callback(code="kc-code", state=state))

    assert res.userinfo.id == "user-42"
    assert res.userinfo.email == "alice@example.com"
    assert res.userinfo.email_verified is True
    assert res.userinfo.first_name == "Alice"
    assert res.userinfo.last_name == "Wonderland"
    assert res.userinfo.display_name == "Alice Wonderland"
    assert res.userinfo.picture == "https://sso.example.com/avatars/alice.png"
    assert discovery_fetches == 1

    # Second instantiation must reuse cached discovery document.
    async with GenericOIDCClient(
        name="keycloak",
        title="Keycloak SSO",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        issuer_url=ISSUER,
    ) as second_client:
        assert second_client.discovery.authorization_endpoint == f"{ISSUER}/protocol/openid-connect/auth"
    assert discovery_fetches == 1


async def test_generic_oidc_manual_endpoints_and_id_token_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    priv_key, jwk = _make_rsa_keypair()
    now = int(time.time())
    id_token = jwt.encode(
        {
            "iss": ISSUER,
            "aud": CLIENT_ID,
            "sub": "oidc-sub-99",
            "email": "bob@example.com",
            "email_verified": "true",
            "preferred_username": "bob_sso",
            "iat": now,
            "exp": now + 300,
        },
        priv_key,
        algorithm="RS256",
        headers={"kid": "kc-rsa-1"},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://auth.example.com/token":
            form = parse_qs(request.content.decode())
            assert "client_secret" not in form
            assert "code_verifier" not in form
            return httpx.Response(
                200,
                json={"access_token": "pub-access", "token_type": "Bearer", "id_token": id_token},
            )
        if url == "https://auth.example.com/jwks.json":
            return httpx.Response(200, json={"keys": [jwk]})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient",
        lambda: real_async_client(transport=transport),
    )

    async with GenericOIDCClient(
        name="custom-id",
        title="Custom ID",
        client_id=CLIENT_ID,
        client_secret="",
        redirect_uri=REDIRECT_URI,
        issuer_url=ISSUER,
        authorization_url="https://auth.example.com/authorize",
        token_url="https://auth.example.com/token",  # noqa: S106
        jwks_uri="https://auth.example.com/jwks.json",
        use_pkce=False,
    ) as client:
        res = await client.callback(OAuth2Callback(code="code-1", state="state-1"))

    assert res.userinfo.id == "oidc-sub-99"
    assert res.userinfo.email == "bob@example.com"
    assert res.userinfo.email_verified is True
    assert res.userinfo.first_name == "bob_sso"
    assert res.userinfo.display_name == "bob_sso"


async def test_generic_oidc_id_token_fallback_rejects_missing_or_invalid_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://auth.example.com/token":
            return httpx.Response(200, json={"access_token": "only-access", "token_type": "Bearer"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient",
        lambda: real_async_client(transport=transport),
    )

    async with GenericOIDCClient(
        name="custom-id",
        title="Custom ID",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        issuer_url=ISSUER,
        authorization_url="https://auth.example.com/authorize",
        token_url="https://auth.example.com/token",  # noqa: S106
        jwks_uri="https://auth.example.com/jwks.json",
    ) as client:
        with pytest.raises(TokenError):
            await client.callback(OAuth2Callback(code="code-1", state="state-1"))


async def test_generic_oidc_rejects_ssrf_urls_in_init_and_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(DiscoveryError):
        GenericOIDCClient(
            name="bad",
            title="Bad",
            client_id=CLIENT_ID,
            client_secret=CLIENT_SECRET,
            redirect_uri=REDIRECT_URI,
            issuer_url="javascript:alert(1)",
        )

    def evil_discovery(request: httpx.Request) -> httpx.Response:
        if str(request.url) == f"{ISSUER}/.well-known/openid-configuration":
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": "https://sso.example.com/auth",
                    "token_endpoint": "http://169.254.169.254/latest/meta-data/",
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(evil_discovery)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient",
        lambda: real_async_client(transport=transport),
    )

    with pytest.raises(DiscoveryError):
        async with GenericOIDCClient(
            name="evil",
            title="Evil",
            client_id=CLIENT_ID,
            client_secret=CLIENT_SECRET,
            redirect_uri=REDIRECT_URI,
            issuer_url=ISSUER,
        ):
            pass


async def test_generic_oidc_convert_userinfo_fallbacks_and_missing_subject() -> None:
    client = GenericOIDCClient(
        name="gitlab",
        title="GitLab",
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri=REDIRECT_URI,
        authorization_url="https://gitlab.example.com/oauth/authorize",
        token_url="https://gitlab.example.com/oauth/token",  # noqa: S106
        userinfo_url="https://gitlab.example.com/oauth/userinfo",
    )

    from_name = await client.convert_userinfo({"id": 77, "name": "Ada Lovelace", "avatar_url": "https://ex/a.png"})
    assert from_name.id == "77"
    assert from_name.first_name == "Ada"
    assert from_name.last_name == "Lovelace"
    assert from_name.picture == "https://ex/a.png"

    minimal = await client.convert_userinfo({"sub": "999"})
    assert minimal.id == "999"
    assert minimal.first_name == "GitLab 999"

    with pytest.raises(UserinfoError):
        await client.convert_userinfo({})


@pytest.mark.parametrize(
    ("raw_url", "valid"),
    [
        ("https://sso.example.com/realms/main", True),
        ("http://localhost:8080/realms/main", True),
        ("http://127.0.0.1:8080/oauth/token", True),
        ("http://example.com/oauth/token", False),
        ("javascript:alert(1)", False),
        ("file:///etc/passwd", False),
        ("https://169.254.169.254/latest/meta-data", False),
        ("https://user:pass@sso.example.com/auth", False),  # pragma: allowlist secret
        ("https://sso.example.com/auth#frag", False),
    ],
)
def test_validate_provider_url(raw_url: str, *, valid: bool) -> None:
    if valid:
        assert validate_provider_url(raw_url, field_label="Test URL") == raw_url
    else:
        with pytest.raises(OAuthProviderValidationError):
            validate_provider_url(raw_url, field_label="Test URL")


@pytest.mark.parametrize(
    ("slug", "valid"),
    [
        ("keycloak", True),
        ("corp_sso-1", True),
        ("ab", True),
        ("a", False),
        ("Keycloak", False),
        ("-bad", False),
        ("google", False),
        ("telegram", False),
        ("yandex", False),
        ("vk", False),
    ],
)
def test_validate_provider_slug(slug: str, *, valid: bool) -> None:
    if valid:
        assert validate_provider_slug(slug) == slug
    else:
        with pytest.raises(OAuthProviderValidationError):
            validate_provider_slug(slug)


def test_validate_button_color() -> None:
    assert validate_button_color("#abc") == "#aabbcc"
    assert validate_button_color("#3B82F6") == "#3b82f6"
    with pytest.raises(OAuthProviderValidationError):
        validate_button_color("red;background:url(x)")
