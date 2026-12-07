"""Минимальный Authorization Code клиент. Полный интерфейс — examples.demo.app."""

import base64
import hashlib
import secrets
from typing import Any
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from examples.basic.config import settings

app = FastAPI()
app.add_middleware(
    SessionMiddleware, secret_key=settings.session_secret, session_cookie="fastid_basic", same_site="lax"
)


@app.get("/login")
def login(request: Request) -> RedirectResponse:
    if not settings.client_id or not settings.client_secret:
        raise HTTPException(503, "Configure FASTID_CLIENT_ID and FASTID_CLIENT_SECRET in .env.examples")
    verifier = secrets.token_urlsafe(48)
    state = secrets.token_urlsafe(32)
    request.session.update(state=state, verifier=verifier)
    params = {
        "response_type": "code",
        "client_id": settings.client_id,
        "redirect_uri": settings.redirect_uri,
        "scope": "openid",
        "state": state,
        "code_challenge_method": "S256",
        "code_challenge": base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode(),
    }
    return RedirectResponse(f"{settings.url}/authorize?{urlencode(params)}", status_code=303)


@app.get("/callback")
async def callback(request: Request, code: str = "", state: str = "", error: str = "") -> Any:
    expected = request.session.pop("state", "")
    verifier = request.session.pop("verifier", "")
    if not expected or not secrets.compare_digest(expected.encode(), state.encode()):
        raise HTTPException(400, "Invalid or expired OAuth state")
    if error or not code:
        raise HTTPException(400, "Authorization was not granted; start again at /login")
    async with httpx.AsyncClient(timeout=10) as client:
        token_response = await client.post(
            f"{settings.url}/api/v1/token",
            data={
                "grant_type": "authorization_code",
                "client_id": settings.client_id,
                "client_secret": settings.client_secret,
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": settings.redirect_uri,
            },
        )
        if token_response.is_error:
            raise HTTPException(502, "FastID rejected the authorization code")
        response = await client.get(
            f"{settings.url}/api/v1/userinfo",
            headers={"Authorization": f"Bearer {token_response.json()['access_token']}"},
        )
        if response.is_error:
            raise HTTPException(502, "FastID could not return userinfo")
        return response.json()
