# ruff: noqa: RUF001
import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from httpx import ASGITransport, AsyncClient
from starlette import status

from examples.demo.app import create_app
from examples.demo.config import DemoSettings
from examples.demo.oauth import OAuthClient, OAuthError


def settings() -> DemoSettings:
    return DemoSettings(_env_file=None, client_id="demo-client", client_secret="demo-secret")  # noqa: S106


def test_invalid_id_token_is_rejected() -> None:
    # Wrong signatures must never become a 'verified' badge.
    oauth = OAuthClient(settings(), AsyncClient())
    with pytest.raises(OAuthError):
        oauth.verify_id_token("not-a-token", {"keys": []}, "http://localhost:8012")


def test_id_token_checks_audience_and_signature() -> None:
    import datetime
    import json

    from jwt.algorithms import RSAAlgorithm

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = {**json.loads(RSAAlgorithm.to_jwk(key.public_key())), "kid": "test", "alg": "RS256"}
    claims = {
        "sub": "user-1",
        "aud": "demo-client",
        "iss": "http://localhost:8012",
        "exp": datetime.datetime.now(datetime.UTC) + datetime.timedelta(minutes=5),
        "iat": datetime.datetime.now(datetime.UTC),
    }
    oauth = OAuthClient(settings(), AsyncClient())
    token = jwt.encode(claims, key, algorithm="RS256", headers={"kid": "test"})
    assert oauth.verify_id_token(token, {"keys": [jwk]}, "http://localhost:8012")["sub"] == "user-1"
    token = jwt.encode({**claims, "aud": "another-client"}, key, algorithm="RS256", headers={"kid": "test"})
    with pytest.raises(OAuthError):
        oauth.verify_id_token(token, {"keys": [jwk]}, "http://localhost:8012")


async def test_demo_flow_keeps_tokens_server_side() -> None:
    calls = []

    def provider(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if request.url.path.endswith("openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": "http://localhost:8012",
                    "authorization_endpoint": "http://localhost:8012/authorize",
                    "token_endpoint": "http://localhost:8012/api/v1/token",
                    "userinfo_endpoint": "http://localhost:8012/api/v1/userinfo",
                    "jwks_uri": "http://localhost:8012/.well-known/jwks.json",
                },
            )
        if request.url.path.endswith("/token"):
            return httpx.Response(
                200,
                json={
                    "access_token": "private-access-token",
                    "refresh_token": "private-refresh-token",
                    "scope": "email offline_access",
                    "expires_in": 3600,
                },
            )
        return httpx.Response(200, json={"sub": "user-1", "email": "demo@example.com"})

    async with AsyncClient(transport=httpx.MockTransport(provider)) as upstream:
        app = create_app(settings(), upstream)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
            page = await browser.get("/")
            assert page.status_code == status.HTTP_200_OK
            sid = browser.cookies["fastid_demo"]
            csrf = app.state.sessions.get(sid).csrf
            denied = await browser.post("/login", data={"csrf_token": "wrong"})
            assert denied.status_code == status.HTTP_403_FORBIDDEN
            response = await browser.post("/login", data={"csrf_token": csrf, "scopes": ["email", "offline_access"]})
            assert response.status_code == status.HTTP_303_SEE_OTHER
            query = parse_qs(urlsplit(response.headers["location"]).query)
            assert query["code_challenge_method"] == ["S256"]
            assert set(query["scope"][0].split()) == {"openid", "email", "offline_access"}
            pending = app.state.sessions.get(sid).pending
            expected = (
                base64.urlsafe_b64encode(hashlib.sha256(pending.verifier.encode()).digest()).rstrip(b"=").decode()
            )
            assert query["code_challenge"] == [expected]
            response = await browser.get("/callback", params={"state": "wrong", "code": "code"})
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            assert not any(r.url.path.endswith("/token") for r in calls)
            response = await browser.get("/callback", params={"state": query["state"][0], "code": "code"})
            assert response.status_code == status.HTTP_303_SEE_OTHER
            new_sid = browser.cookies["fastid_demo"]
            assert new_sid != sid
            assert "private" not in str(browser.cookies)
            assert app.state.sessions.get(new_sid).tokens["access_token"] == "private-access-token"  # noqa: S105
            token_call = next(r for r in calls if r.url.path.endswith("/token"))
            assert parse_qs(token_call.content.decode())["code_verifier"] == [pending.verifier]
            response = await browser.get("/callback", params={"state": query["state"][0], "code": "code"})
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            csrf = app.state.sessions.get(new_sid).csrf
            response = await browser.post("/refresh", data={"csrf_token": csrf})
            assert response.status_code == status.HTTP_303_SEE_OTHER
            response = await browser.get("/")
            assert "demo@example.com" in response.text
            assert "private-access-token" not in response.text
            token_page = await browser.get("/", params={"view": "tokens"})
            assert "private-access-token" in token_page.text
            assert 'id="permissions"' not in token_page.text
            response = await browser.post("/logout", data={"csrf_token": csrf})
            assert response.status_code == status.HTTP_303_SEE_OTHER
            assert app.state.sessions.get(new_sid) is None


async def test_denial_and_expiry() -> None:
    import time

    app = create_app(settings(), AsyncClient())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        await browser.get("/")
        session = app.state.sessions.get(browser.cookies["fastid_demo"])
        from examples.demo.sessions import PendingAuthorization

        session.pending = PendingAuthorization("state", "verifier", ["openid"], time.monotonic())
        response = await browser.get("/callback", params={"state": "state", "error": "access_denied"})
        assert response.status_code == status.HTTP_303_SEE_OTHER
        assert session.pending is None
        response = await browser.get("/")
        assert "Access was not granted" in response.text
        session.pending = PendingAuthorization("state", "verifier", ["openid"], time.monotonic() - 601)
        response = await browser.get("/callback", params={"state": "state", "code": "code"})
        assert response.status_code == status.HTTP_400_BAD_REQUEST


async def test_missing_oidc_token_is_rejected() -> None:
    async with AsyncClient() as upstream:
        oauth = OAuthClient(settings(), upstream)
        with pytest.raises(OAuthError):
            await oauth.validated_claims({"scope": "openid", "access_token": "opaque"}, require_id=True)


async def test_discovery_cannot_send_secret_to_another_origin() -> None:
    document = {
        "issuer": "http://localhost:8012",
        "authorization_endpoint": "http://localhost:8012/authorize",
        "token_endpoint": "https://another.example/token",
        "userinfo_endpoint": "http://localhost:8012/api/v1/userinfo",
        "jwks_uri": "http://localhost:8012/.well-known/jwks.json",
    }
    async with AsyncClient(
        transport=httpx.MockTransport(lambda _request: httpx.Response(200, json=document))
    ) as upstream:
        with pytest.raises(OAuthError):
            await OAuthClient(settings(), upstream).discovery()


async def test_configuration_and_post_guards() -> None:
    app = create_app(DemoSettings(_env_file=None, client_id="", client_secret=""))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        response = await browser.get("/")
        assert "Connect your application" in response.text
        session = app.state.sessions.get(browser.cookies["fastid_demo"])
        for path in ("/refresh", "/userinfo", "/logout"):
            response = await browser.post(path, data={"csrf_token": "wrong"})
            assert response.status_code == status.HTTP_403_FORBIDDEN
        response = await browser.post("/refresh", data={"csrf_token": session.csrf})
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "No refresh token" in response.text
        response = await browser.post("/login", data={"csrf_token": session.csrf})
        assert response.status_code == status.HTTP_400_BAD_REQUEST


def test_sessions_expire_and_store_has_a_limit() -> None:
    from examples.demo.sessions import MAX_SESSIONS, SessionStore

    store = SessionStore(ttl=1)
    sid, session = store.create()
    session.created_at -= 2
    assert store.get(sid) is None
    for _ in range(MAX_SESSIONS + 1):
        store.create()
    assert len(store.records) == MAX_SESSIONS


async def test_login_policy_allows_redirect_to_fastid() -> None:
    app = create_app(settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        response = await browser.get("/")
        policy = response.headers["content-security-policy"]
        assert "form-action 'self' http://localhost:8012" in policy


async def test_playground_views_are_separate_and_errors_do_not_stick() -> None:
    app = create_app(settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        start = await browser.get("/")
        assert 'id="permissions"' in start.text
        assert 'id="token-inspector"' not in start.text
        tokens = await browser.get("/", params={"view": "tokens"})
        assert 'id="token-inspector"' in tokens.text
        assert 'id="permissions"' not in tokens.text
        error = await browser.get("/callback", params={"state": "used", "code": "used"})
        assert error.status_code == status.HTTP_400_BAD_REQUEST
        assert "The sign-in request has expired" in error.text
        fresh = await browser.get("/")
        assert "The sign-in request has expired" not in fresh.text


async def test_container_provider_transport_preserves_public_issuer_and_browser_url() -> None:
    config = DemoSettings(
        _env_file=None,
        provider_url="http://localhost:8012",
        internal_provider_url="http://fastid-app:8000",
        client_id="demo",
    )
    calls: list[httpx.Request] = []

    def provider(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert request.url.host == "fastid-app"
        assert request.url.port == urlsplit(config.internal_provider_url).port
        if request.url.path.endswith("openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": config.provider_url,
                    "authorization_endpoint": config.provider_url + "/authorize",
                    "token_endpoint": config.provider_url + "/token",
                    "userinfo_endpoint": config.provider_url + "/userinfo",
                    "jwks_uri": config.provider_url + "/jwks",
                },
            )
        return httpx.Response(200, json={"sub": "demo-user"})

    async with AsyncClient(transport=httpx.MockTransport(provider)) as client:
        oauth = OAuthClient(config, client)
        url = await oauth.authorization_url("state", "verifier", ["openid"])
        assert url.startswith(config.provider_url + "/authorize?")
        assert (await oauth.discovery())["issuer"] == config.provider_url
        assert (await oauth.userinfo("token"))["sub"] == "demo-user"
        assert [request.url.path for request in calls] == ["/.well-known/openid-configuration", "/userinfo"]


@pytest.mark.parametrize("language", ["en", "ru"])
async def test_playground_localizes_all_views_and_preserves_language(language: str) -> None:
    app = create_app(settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        response = await browser.get("/", params={"lang": language, "view": "tokens"})
        assert response.headers["content-language"] == language
        assert f'<html lang="{language}">' in response.text
        assert 'href="/?view=tokens&amp;lang=en"' in response.text
        assert 'href="/?view=tokens&amp;lang=ru"' in response.text
        assert browser.cookies["fastid_demo_language"] == language
        labels = {
            "en": [
                "What to request from FastID",
                "Your account will appear here",
                "Show token",
                "Session activity",
                "Authorization flow",
            ],
            "ru": [
                "Что запросить у FastID",
                "Здесь появится ваш аккаунт",
                "Показать токен",
                "Журнал сессии",
                "Поток авторизации",
            ],
        }
        session = app.state.sessions.get(browser.cookies["fastid_demo"])
        for view, label in zip(("connect", "account", "tokens", "diagnostics", "flow"), labels[language], strict=True):
            # Keep account empty, then populate tokens to exercise the token drawers.
            if view == "tokens":
                session.tokens = {"access_token": "private-test-token", "scope": "email"}
                session.userinfo = {"sub": "user-1", "first_name": "Алексей", "email": "demo@example.com"}
            response = await browser.get("/", params={"view": view})
            assert label in response.text
            assert response.headers["content-language"] == language
            assert 'href="/?view=account"' in response.text
            assert 'href="/?view=tokens"' in response.text
            if session.tokens:
                assert "Алексей" in response.text
        error = await browser.post("/refresh", data={"csrf_token": "wrong"})
        assert error.status_code == status.HTTP_403_FORBIDDEN
        assert ("CSRF validation failed." if language == "en" else "Проверка CSRF не пройдена.") in error.text
        response = await browser.post("/logout", data={"csrf_token": session.csrf})
        assert response.status_code == status.HTTP_303_SEE_OTHER
        response = await browser.get("/")
        assert response.headers["content-language"] == language
        assert ("Signed out of the demo." if language == "en" else "Вы вышли из демо.") in response.text


async def test_playground_defaults_to_english_and_rejects_unsupported_language() -> None:
    app = create_app(settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        for params in ({}, {"lang": "unsupported"}, {"lang": "<script>"}):
            response = await browser.get("/", params=params)
            assert response.headers["content-language"] == "en"
            assert '<html lang="en">' in response.text
            assert "What to request from FastID" in response.text
        await browser.get("/", params={"lang": "ru"})
        response = await browser.get("/", params={"lang": "en"})
        assert "What to request from FastID" in response.text
        assert browser.cookies["fastid_demo_language"] == "en"


@pytest.mark.parametrize("language", ["en", "ru"])
async def test_playground_localizes_provider_errors_without_exposing_response(language: str) -> None:
    async with AsyncClient(
        transport=httpx.MockTransport(lambda _request: httpx.Response(500, text="private-secret"))
    ) as upstream:
        app = create_app(settings(), upstream)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
            await browser.get("/", params={"lang": language})
            session = app.state.sessions.get(browser.cookies["fastid_demo"])
            response = await browser.post("/login", data={"csrf_token": session.csrf})
            assert response.status_code == status.HTTP_400_BAD_REQUEST
            message = "FastID did not respond correctly." if language == "en" else "FastID не ответил корректно."
            assert message in response.text
            assert "private-secret" not in response.text


async def test_playground_serves_favicon() -> None:
    app = create_app(settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        page = await browser.get("/")
        assert '<link rel="icon" type="image/svg+xml" href="/static/playground.svg?v=2">' in page.text
        for path in ("/favicon.ico", "/static/playground.svg"):
            icon = await browser.get(path)
            assert icon.status_code == status.HTTP_200_OK
            assert "image/svg+xml" in icon.headers["content-type"]
            assert "<svg" in icon.text


async def test_playground_detects_accept_language_and_allows_manual_override() -> None:
    app = create_app(settings())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost:8742") as browser:
        ru_response = await browser.get("/", headers={"Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8"})
        assert ru_response.headers["content-language"] == "ru"
        assert "Что запросить у FastID" in ru_response.text
        override = await browser.get("/", params={"lang": "en"}, headers={"Accept-Language": "ru-RU,ru;q=0.9"})
        assert override.headers["content-language"] == "en"
        assert "What to request from FastID" in override.text
        persisted = await browser.get("/", headers={"Accept-Language": "ru-RU,ru;q=0.9"})
        assert persisted.headers["content-language"] == "en"
        assert "What to request from FastID" in persisted.text
