import base64
import hashlib
import re
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from httpx import AsyncClient, Response
from starlette import status

from fastid.apps.schemas import AppDTO
from fastid.auth.dependencies import cookie_transport
from fastid.auth.grants import AuthorizationCodeGrant
from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.cache.storage import RedisStorage
from fastid.database.uow import SQLAlchemyUOW
from tests.dependencies import get_test_cache


def consent_form(response: Response, **values: str) -> dict[str, str]:
    csrf_match = re.search(r'name="csrf_token" value="([^"]+)"', response.text)
    assert csrf_match is not None
    return {"csrf_token": csrf_match[1], **values}


async def start_consent(
    frontend_client: AsyncClient,
    oauth_app: AppDTO,
    user_token: TokenResponse,
    **params: str,
) -> Response:
    assert user_token.access_token is not None
    frontend_client.cookies.set(cookie_transport.name, user_token.access_token)
    return await frontend_client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": oauth_app.client_id,
            "redirect_uri": oauth_app.redirect_uris.split(";")[0],
            "state": "test-state",
            "scope": "openid email name offline_access",
            **params,
        },
    )


async def test_consent_requires_explicit_post(
    frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse
) -> None:
    response = await start_consent(frontend_client, oauth_app, user_token)
    assert response.status_code == status.HTTP_200_OK
    assert "csrf_token" in response.text
    assert 'id="permission-email" checked' in response.text
    assert 'id="permission-name" checked' in response.text
    assert 'id="permission-offline_access">' in response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"


@pytest.mark.parametrize("scope", ["openid admin", "openid unknown", "*"])
async def test_consent_rejects_unknown_permissions(
    frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse, scope: str
) -> None:
    response = await start_consent(frontend_client, oauth_app, user_token, scope=scope)
    assert response.status_code == status.HTTP_400_BAD_REQUEST


async def test_consent_csrf_and_replay(
    frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse
) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token)
    response = await frontend_client.post(
        "/authorize",
        data={"csrf_token": "wrong", "decision": "approve"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
    form = consent_form(page, decision="approve")
    response = await frontend_client.post(
        "/authorize", data=form, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    assert response.status_code == status.HTTP_303_SEE_OTHER
    response = await frontend_client.post(
        "/authorize", data=form, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


async def test_consent_denied(frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token)
    response = await frontend_client.post(
        "/authorize",
        data=consent_form(page, decision="deny"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == status.HTTP_303_SEE_OTHER
    query = parse_qs(urlsplit(response.headers["location"]).query)
    assert query["error"] == ["access_denied"]
    assert query["state"] == ["test-state"]
    assert "code" not in query


async def test_consent_cannot_add_permissions(
    frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse
) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token, scope="openid")
    response = await frontend_client.post(
        "/authorize",
        data=consent_form(page, decision="approve", scopes="email"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.parametrize("selected", ["", "email", "name", "offline_access"])
async def test_consent_limits_claims(
    client: AsyncClient, frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse, selected: str
) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token)
    response = await frontend_client.post(
        "/authorize",
        data=consent_form(page, decision="approve", scopes=selected),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == status.HTTP_303_SEE_OTHER
    code = parse_qs(urlsplit(response.headers["location"]).query)["code"][0]
    response = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "client_id": oauth_app.client_id,
            "client_secret": oauth_app.client_secret,
            "code": code,
            "redirect_uri": oauth_app.redirect_uris.split(";")[0],
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == status.HTTP_200_OK
    token = response.json()
    assert set(token["scope"].split()) == {"openid", *selected.split()}
    claims = jwt.decode(token["id_token"], options={"verify_signature": False})
    assert ("email" in claims) == (selected == "email")
    assert ("name" in claims) == (selected == "name")
    assert bool(token["refresh_token"]) == (selected == "offline_access")
    info = await client.get("/userinfo", headers={"Authorization": f"Bearer {token['access_token']}"})
    assert info.status_code == status.HTTP_200_OK
    assert ("email" in info.json()) == (selected == "email")
    assert ("first_name" in info.json()) == (selected == "name")
    assert "telegram_id" not in info.json()
    if selected == "offline_access":
        refreshed = await client.post(
            "/token",
            data={
                "grant_type": "refresh_token",
                "client_id": oauth_app.client_id,
                "client_secret": oauth_app.client_secret,
                "refresh_token": token["refresh_token"],
            },
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert refreshed.status_code == status.HTTP_200_OK
        info = await client.get("/userinfo", headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"})
        assert "email" not in info.json()


@pytest.mark.parametrize("failure", ["verifier", "redirect", "downgrade", "none"])
async def test_consent_code_binding(
    client: AsyncClient, frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse, failure: str
) -> None:
    verifier = "a" * 43
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    page = await start_consent(
        frontend_client, oauth_app, user_token, code_challenge=challenge, code_challenge_method="S256"
    )
    response = await frontend_client.post(
        "/authorize",
        data=consent_form(page, decision="approve"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == status.HTTP_303_SEE_OTHER
    code = parse_qs(urlsplit(response.headers["location"]).query)["code"][0]
    response = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "client_id": oauth_app.client_id,
            "client_secret": oauth_app.client_secret,
            "code": code,
            "redirect_uri": "https://wrong.example" if failure == "redirect" else oauth_app.redirect_uris.split(";")[0],
            "code_verifier": "b" * 43 if failure == "verifier" else "" if failure == "downgrade" else verifier,
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == (status.HTTP_200_OK if failure == "none" else status.HTTP_401_UNAUTHORIZED)


async def test_consent_resumes_after_login(
    frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse
) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token)
    frontend_client.cookies.delete(cookie_transport.name)
    page = await frontend_client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": oauth_app.client_id,
            "redirect_uri": oauth_app.redirect_uris.split(";")[0],
            "scope": "openid email",
        },
    )
    assert 'id="loginForm"' in page.text
    assert user_token.access_token is not None
    frontend_client.cookies.set(cookie_transport.name, user_token.access_token)
    page = await frontend_client.get("/authorize")
    assert page.status_code == status.HTTP_200_OK
    assert 'value="email"' in page.text
    assert 'value="offline_access"' not in page.text


@pytest.mark.parametrize(("challenge", "method"), [("short", "S256"), ("a" * 43, "plain"), ("", "S256")])
async def test_consent_rejects_invalid_pkce(
    frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse, challenge: str, method: str
) -> None:
    page = await start_consent(
        frontend_client, oauth_app, user_token, code_challenge=challenge, code_challenge_method=method
    )
    assert page.status_code == status.HTTP_400_BAD_REQUEST


async def test_consent_expired(frontend_client: AsyncClient, oauth_app: AppDTO, user_token: TokenResponse) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token)
    form = consent_form(page, decision="approve")
    await get_test_cache().delete(f"consent:{form['csrf_token']}")
    response = await frontend_client.post(
        "/authorize", data=form, headers={"Content-Type": "application/x-www-form-urlencoded"}
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


async def test_delegated_token_cannot_use_account_session(
    client: AsyncClient,
    frontend_client: AsyncClient,
    oauth_app: AppDTO,
    user_token: TokenResponse,
) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token)
    response = await frontend_client.post(
        "/authorize",
        data=consent_form(page, decision="approve"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    code = parse_qs(urlsplit(response.headers["location"]).query)["code"][0]
    response = await client.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "client_id": oauth_app.client_id,
            "client_secret": oauth_app.client_secret,
            "code": code,
            "redirect_uri": oauth_app.redirect_uris.split(";")[0],
        },
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    delegated = response.json()["access_token"]
    frontend_client.cookies.set(cookie_transport.name, delegated)
    response = await frontend_client.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": oauth_app.client_id,
            "redirect_uri": oauth_app.redirect_uris.split(";")[0],
            "scope": "openid email offline_access",
        },
    )
    assert 'id="loginForm"' in response.text
    assert 'name="csrf_token"' not in response.text
    response = await frontend_client.get("/profile")
    assert response.status_code == status.HTTP_307_TEMPORARY_REDIRECT
    assert response.headers["location"] == "/login"
    response = await client.patch(
        "/users/me/profile", json={"first_name": "Changed"}, headers={"Authorization": f"Bearer {delegated}"}
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
    response = await client.get("/userinfo", headers={"Authorization": f"Bearer {delegated}"})
    assert response.status_code == status.HTTP_200_OK


async def test_consent_non_ascii_csrf_is_rejected(
    frontend_client: AsyncClient,
    oauth_app: AppDTO,
    user_token: TokenResponse,
) -> None:
    await start_consent(frontend_client, oauth_app, user_token)
    response = await frontend_client.post(
        "/authorize",
        data={"csrf_token": "неверный", "decision": "approve"},
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


async def test_delegated_login_event_omits_unapproved_data(
    uow: SQLAlchemyUOW,
    cache: RedisStorage,
    user: UserDTO,
    oauth_app: AppDTO,
) -> None:
    record = await uow.users.get(user.id)
    grant = AuthorizationCodeGrant(uow, cache, "http://testserver")
    auth = grant.grant(record, "openid", oauth_client_id=oauth_app.client_id)
    assert auth.user is not None
    assert auth.user.id == user.id
    assert auth.user.email is None
    assert auth.user.first_name is None
    assert auth.user.telegram_id is None
    assert auth.user.is_superuser is None


async def test_consent_policy_allows_registered_callback(
    frontend_client: AsyncClient,
    oauth_app: AppDTO,
    user_token: TokenResponse,
) -> None:
    page = await start_consent(frontend_client, oauth_app, user_token)
    target = urlsplit(oauth_app.redirect_uris.split(";")[0])
    origin = f"{target.scheme}://{target.netloc}"
    assert f"form-action 'self' {origin}" in page.headers["content-security-policy"]
