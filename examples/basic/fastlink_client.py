# ruff: noqa: RUF001, RUF002, RUF003
"""Минимальная интеграция через FastLink с проверкой state и PKCE."""

import base64
import hashlib
import secrets
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastlink import FastLink
from fastlink.schemas import OAuth2Callback, ProviderMeta
from starlette.middleware.sessions import SessionMiddleware

from examples.basic.config import settings

app = FastAPI()
app.add_middleware(
    SessionMiddleware, secret_key=settings.session_secret, session_cookie="fastid_basic", same_site="lax"
)


def create_client() -> FastLink:
    # Отдельный экземпляр на запрос: FastLink хранит HTTP-клиент и токен в экземпляре.
    return FastLink(
        ProviderMeta(server_url=settings.url, scope=["openid"]),
        settings.client_id,
        settings.client_secret,
        settings.redirect_uri,
    )


@app.get("/login")
async def login(request: Request) -> RedirectResponse:
    if not settings.client_id or not settings.client_secret:
        raise HTTPException(503, "Configure FASTID_CLIENT_ID and FASTID_CLIENT_SECRET in .env.examples")
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(32)
    request.session.update(state=state, verifier=verifier)
    async with create_client() as fastid:
        url = await fastid.login_url(
            state=state,
            params={
                "code_challenge_method": "S256",
                "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
                .rstrip(b"=")
                .decode(),
            },
        )
    return RedirectResponse(url, status_code=303)


@app.get("/callback")
async def callback(request: Request, code: str = "", state: str = "", error: str = "") -> Any:
    expected = request.session.pop("state", "")
    verifier = request.session.pop("verifier", "")
    if not expected or not secrets.compare_digest(expected.encode(), state.encode()):
        raise HTTPException(400, "Invalid or expired OAuth state")
    if error or not code:
        raise HTTPException(400, "Authorization was not granted; start again at /login")
    async with create_client() as fastid:
        call = OAuth2Callback(code=code, state=state, redirect_uri=settings.redirect_uri)
        await fastid.login(call, body={"code_verifier": verifier})
        return await fastid.userinfo()
