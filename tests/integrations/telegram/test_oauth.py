from __future__ import annotations

import json
import time
from typing import TYPE_CHECKING, Any
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from fastid.auth.schemas import OAuth2Callback
from fastid.integrations.exceptions import TokenError, UserinfoError
from fastid.integrations.telegram.oauth import TelegramSSO
from fastid.integrations.utils import generate_pkce_challenge, generate_pkce_verifier

if TYPE_CHECKING:
    from collections.abc import Iterator

CLIENT_ID = "test-telegram-client-id"
CLIENT_SECRET = "test-telegram-client-secret"  # noqa: S105  # pragma: allowlist secret
REDIRECT_URI = "https://example.com/api/v1/oauth/callback/telegram"


def _make_rsa_keypair(kid: str = "tg-rsa-1") -> tuple[rsa.RSAPrivateKey, dict[str, Any]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = kid
    jwk["use"] = "sig"
    jwk["alg"] = "RS256"
    return private_key, jwk


def _make_ec_keypair(kid: str = "tg-ec-1") -> tuple[ec.EllipticCurvePrivateKey, dict[str, Any]]:
    private_key = ec.generate_private_key(ec.SECP256R1())
    jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = kid
    jwk["use"] = "sig"
    jwk["alg"] = "ES256"
    return private_key, jwk


def _sign_id_token(
    private_key: Any,
    *,
    algorithm: str,
    kid: str | None = "tg-rsa-1",
    claims: dict[str, Any] | None = None,
) -> str:
    now = int(time.time())
    payload: dict[str, Any] = {
        "iss": "https://oauth.telegram.org",
        "aud": CLIENT_ID,
        "sub": "123456789",
        "name": "Pavel Durov",
        "preferred_username": "durov",
        "picture": "https://t.me/i/userpic/320/durov.jpg",
        "iat": now,
        "exp": now + 300,
    }
    if claims is not None:
        payload.update(claims)
    headers = {"kid": kid} if kid is not None else None
    return jwt.encode(payload, private_key, algorithm=algorithm, headers=headers)


@pytest.fixture(autouse=True)
def _clear_telegram_jwks_cache() -> Iterator[None]:
    TelegramSSO.clear_jwks_cache()
    yield
    TelegramSSO.clear_jwks_cache()


async def test_pkce_and_state_enabled_by_default() -> None:
    client = TelegramSSO(CLIENT_ID, CLIENT_SECRET, REDIRECT_URI)
    state = "random-state-with-at-least-32-bytes"

    login_url = await client.login_url(state=state)
    parsed = urlparse(login_url)
    params = parse_qs(parsed.query)

    verifier = generate_pkce_verifier(state, CLIENT_SECRET)
    assert parsed.scheme == "https"
    assert parsed.netloc == "oauth.telegram.org"
    assert parsed.path == "/auth"
    assert params["response_type"] == ["code"]
    assert params["client_id"] == [CLIENT_ID]
    assert params["scope"] == ["openid profile"]
    assert params["redirect_uri"] == [REDIRECT_URI]
    assert params["state"] == [state]
    assert params["code_challenge"] == [generate_pkce_challenge(verifier)]
    assert params["code_challenge_method"] == ["S256"]

    callback = OAuth2Callback(code="tg-auth-code", state=state)
    request = client._prepare_token_request(callback)  # noqa: SLF001
    token_params = parse_qs(request.content.decode())
    assert token_params["grant_type"] == ["authorization_code"]
    assert token_params["code"] == ["tg-auth-code"]
    assert token_params["code_verifier"] == [verifier]
    assert token_params["redirect_uri"] == [REDIRECT_URI]
    assert token_params["client_id"] == [CLIENT_ID]
    assert token_params["client_secret"] == [CLIENT_SECRET]


@pytest.mark.parametrize("algorithm", ["RS256", "ES256"])
async def test_callback_exchanges_code_and_verifies_id_token_via_jwks(
    monkeypatch: pytest.MonkeyPatch,
    algorithm: str,
) -> None:
    rsa_priv, rsa_jwk = _make_rsa_keypair()
    ec_priv, ec_jwk = _make_ec_keypair()
    key_map: dict[str, tuple[Any, str]] = {
        "RS256": (rsa_priv, "tg-rsa-1"),
        "ES256": (ec_priv, "tg-ec-1"),
    }
    priv_key, kid = key_map[algorithm]
    id_token = _sign_id_token(priv_key, algorithm=algorithm, kid=kid)
    state = "test-state-value-123456"
    expected_verifier = generate_pkce_verifier(state, CLIENT_SECRET)

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://oauth.telegram.org/token":
            form = parse_qs(request.content.decode())
            assert form["code"] == ["auth-code-123"]
            assert form["code_verifier"] == [expected_verifier]
            assert form["client_id"] == [CLIENT_ID]
            return httpx.Response(
                200,
                json={
                    "access_token": "tg-access-token",
                    "token_type": "Bearer",
                    "expires_in": 3600,
                    "id_token": id_token,
                },
            )
        if str(request.url) == "https://oauth.telegram.org/.well-known/jwks.json":
            return httpx.Response(200, json={"keys": [rsa_jwk, ec_jwk]})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient", lambda: real_async_client(transport=transport)
    )

    async with TelegramSSO(CLIENT_ID, CLIENT_SECRET, REDIRECT_URI) as client:
        response = await client.callback(OAuth2Callback(code="auth-code-123", state=state))

    assert response.userinfo.id == "123456789"
    assert response.userinfo.first_name == "Pavel"
    assert response.userinfo.last_name == "Durov"
    assert response.userinfo.display_name == "Pavel Durov"
    assert response.userinfo.picture == "https://t.me/i/userpic/320/durov.jpg"
    assert response.userinfo.email is None
    assert response.userinfo.email_verified is False


@pytest.mark.parametrize(
    "scenario",
    [
        "wrong_signature",
        "wrong_audience",
        "wrong_issuer",
        "expired",
        "missing_subject",
        "unknown_kid",
        "unsupported_alg",
    ],
)
async def test_id_token_verification_rejects_invalid_tokens(
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
) -> None:
    rsa_priv, rsa_jwk = _make_rsa_keypair()
    other_priv, _ = _make_rsa_keypair(kid="other-key")
    now = int(time.time())

    if scenario == "wrong_signature":
        id_token = _sign_id_token(other_priv, algorithm="RS256", kid="tg-rsa-1")
    elif scenario == "wrong_audience":
        id_token = _sign_id_token(rsa_priv, algorithm="RS256", claims={"aud": "other-client-id"})
    elif scenario == "wrong_issuer":
        id_token = _sign_id_token(rsa_priv, algorithm="RS256", claims={"iss": "https://evil.example.com"})
    elif scenario == "expired":
        id_token = _sign_id_token(rsa_priv, algorithm="RS256", claims={"iat": now - 600, "exp": now - 60})
    elif scenario == "missing_subject":
        id_token = _sign_id_token(rsa_priv, algorithm="RS256", claims={"sub": ""})
    elif scenario == "unknown_kid":
        id_token = _sign_id_token(rsa_priv, algorithm="RS256", kid="missing-kid")
    else:
        id_token = jwt.encode(
            {"iss": "https://oauth.telegram.org", "aud": CLIENT_ID, "sub": "123", "exp": now + 60},
            "shared-hmac-secret-at-least-32-bytes",
            algorithm="HS256",
            headers={"kid": "tg-rsa-1"},
        )

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://oauth.telegram.org/token":
            return httpx.Response(
                200,
                json={"access_token": "tg-access", "token_type": "Bearer", "id_token": id_token},
            )
        if str(request.url) == "https://oauth.telegram.org/.well-known/jwks.json":
            return httpx.Response(200, json={"keys": [rsa_jwk]})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient", lambda: real_async_client(transport=transport)
    )

    async with TelegramSSO(CLIENT_ID, CLIENT_SECRET, REDIRECT_URI) as client:
        with pytest.raises(TokenError):
            await client.callback(OAuth2Callback(code="code", state="state"))


async def test_userinfo_rejects_missing_id_token(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "https://oauth.telegram.org/token":
            return httpx.Response(200, json={"access_token": "tg-access", "token_type": "Bearer"})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient", lambda: real_async_client(transport=transport)
    )

    async with TelegramSSO(CLIENT_ID, CLIENT_SECRET, REDIRECT_URI) as client:
        with pytest.raises(TokenError):
            await client.callback(OAuth2Callback(code="code", state="state"))


async def test_jwks_caching_and_key_rotation_refresh(monkeypatch: pytest.MonkeyPatch) -> None:
    rsa_priv_1, rsa_jwk_1 = _make_rsa_keypair(kid="kid-1")
    rsa_priv_2, rsa_jwk_2 = _make_rsa_keypair(kid="kid-2")
    current_keys = [rsa_jwk_1]
    jwks_fetches = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal jwks_fetches
        if str(request.url) == "https://oauth.telegram.org/.well-known/jwks.json":
            jwks_fetches += 1
            return httpx.Response(200, json={"keys": current_keys})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        "fastid.integrations.base.oauth.httpx.AsyncClient", lambda: real_async_client(transport=transport)
    )

    tok1 = _sign_id_token(rsa_priv_1, algorithm="RS256", kid="kid-1")
    tok2 = _sign_id_token(rsa_priv_2, algorithm="RS256", kid="kid-2")

    async with TelegramSSO(CLIENT_ID, CLIENT_SECRET, REDIRECT_URI) as client:
        await client.verify_id_token(tok1)
        await client.verify_id_token(tok1)
        assert jwks_fetches == 1

        # Simulate key rotation on Telegram's JWKS endpoint.
        current_keys = [rsa_jwk_1, rsa_jwk_2]
        claims = await client.verify_id_token(tok2)
        assert claims["sub"] == "123456789"
        expected_fetches = 2
        assert jwks_fetches == expected_fetches


async def test_convert_userinfo_claim_variants() -> None:
    client = TelegramSSO(CLIENT_ID, CLIENT_SECRET, REDIRECT_URI)

    single_name = await client.convert_userinfo({"sub": "101", "name": "Alice"})
    assert single_name.id == "101"
    assert single_name.first_name == "Alice"
    assert single_name.last_name is None
    assert single_name.display_name == "Alice"

    username_only = await client.convert_userinfo({"id": 202, "preferred_username": "bob_tg"})
    assert username_only.id == "202"
    assert username_only.first_name == "bob_tg"
    assert username_only.last_name is None
    assert username_only.display_name == "bob_tg"

    minimal = await client.convert_userinfo({"sub": "303"})
    assert minimal.id == "303"
    assert minimal.first_name == "Telegram 303"
    assert minimal.last_name is None
    assert minimal.display_name is None

    with pytest.raises(UserinfoError):
        await client.convert_userinfo({})
