# ruff: noqa: RUF001, RUF003
import secrets
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote, urlsplit

import httpx
import jwt
from fastapi import FastAPI, Form, Request
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from examples.demo.config import DemoSettings
from examples.demo.i18n import LANGUAGE_COOKIE, LANGUAGES, parse_accept_language, translate
from examples.demo.oauth import OAuthClient, OAuthError
from examples.demo.sessions import DemoSession, PendingAuthorization, SessionStore

AUTHORIZATION_TTL = 600
ROOT = Path(__file__).parent
COOKIE = "fastid_demo"
PERMISSIONS = [
    ("email", "Email address", "Email address and verification status", "mail"),
    ("name", "First and last name", "Name for a personal greeting", "user"),
    ("offline_access", "Offline access", "Refresh token to extend the session", "refresh"),
]


def format_remaining(seconds: int | None, language: str = "en") -> str:
    if seconds is None:
        return "-"
    if seconds <= 0:
        return translate("Expired", language)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours} {translate('h', language)} {minutes} {translate('min', language)}"
    if minutes:
        return f"{minutes} {translate('min', language)} {secs} {translate('s', language)}"
    return f"{secs} {translate('s', language)}"


def permission_label(count: int, language: str) -> str:
    if language == "ru":
        if count % 10 == 1 and count % 100 != 11:  # noqa: PLR2004
            return "право"
        if count % 10 in {2, 3, 4} and count % 100 not in {12, 13, 14}:
            return "права"
        return "прав"
    return "permission" if count == 1 else "permissions"


def create_app(settings: DemoSettings | None = None, upstream: httpx.AsyncClient | None = None) -> FastAPI:  # noqa: PLR0915
    settings = settings or DemoSettings()
    client = upstream or httpx.AsyncClient(timeout=10, follow_redirects=False)
    oauth = OAuthClient(settings, client)
    provider = urlsplit(settings.provider_url)
    provider_origin = f"{provider.scheme}://{quote(provider.netloc, safe=':[]-._')}"
    store = SessionStore(settings.session_ttl)
    templates = Jinja2Templates(directory=str(ROOT / "templates"))

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        if upstream is None:
            await client.aclose()

    app = FastAPI(title="FastID Demo", lifespan=lifespan)
    app.state.sessions = store
    app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")

    @app.middleware("http")
    async def session_middleware(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        from_query = request.query_params.get("lang")
        valid_query = from_query if from_query in LANGUAGES else None
        from_cookie = request.cookies.get(LANGUAGE_COOKIE)
        valid_cookie = from_cookie if from_cookie in LANGUAGES else None
        request.state.language = (
            valid_query or valid_cookie or parse_accept_language(request.headers.get("accept-language")) or "en"
        )
        sid = request.cookies.get(COOKIE, "")
        session = store.get(sid)
        if session is None:
            sid, session = store.create()
        request.state.session = session
        request.state.session_id = sid
        response = await call_next(request)
        response.set_cookie(
            COOKIE,
            request.state.session_id,
            httponly=True,
            samesite="lax",
            secure=settings.redirect_uri.startswith("https:"),
            max_age=settings.session_ttl,
        )
        response.headers["Content-Language"] = request.state.language
        if valid_query is not None:
            response.set_cookie(
                LANGUAGE_COOKIE,
                valid_query,
                httponly=True,
                samesite="lax",
                secure=settings.redirect_uri.startswith("https:"),
                max_age=31536000,
            )
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Content-Security-Policy": f"default-src 'self'; style-src 'self'; script-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self' {provider_origin}",
            }
        )
        return response

    def render(request: Request, status_code: int = 200) -> Response:
        session = request.state.session
        language = request.state.language
        view = request.query_params.get("view") or ("account" if session.tokens else "connect")
        if view not in {"connect", "account", "tokens", "diagnostics", "flow"}:
            view = "account" if session.tokens else "connect"
        if request.url.path == "/login":
            view = "connect"
        elif request.url.path == "/refresh":
            view = "tokens"
        error, notice = session.error, session.notice
        session.error = session.notice = ""
        decoded = {}
        for name in ("access_token", "refresh_token"):
            if session.tokens.get(name):
                try:
                    decoded[name] = jwt.decode(session.tokens[name], options={"verify_signature": False})
                except jwt.PyJWTError:
                    decoded[name] = {"info": translate("Opaque token: claims unavailable", language)}
        remaining = max(0, int(session.expires_at - time.time())) if session.expires_at else None
        first_name = session.userinfo.get("first_name") or ""
        last_name = session.userinfo.get("last_name") or ""
        full_name = (
            f"{first_name} {last_name}".strip() or session.claims.get("name") or translate("FastID account", language)
        )
        avatar_letter = (first_name or session.userinfo.get("email") or full_name or "U")[:1].upper()
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "view": view,
                "language": language,
                "t": lambda message: translate(message, language),
                "permission_label": permission_label(len(session.tokens.get("scope", "").split()), language),
                "error": translate(error, language),
                "notice": translate(notice, language),
                "settings": settings,
                "provider_host": provider.netloc,
                "session": session,
                "permissions": PERMISSIONS,
                "metadata": oauth.document,
                "decoded": decoded,
                "granted": session.tokens.get("scope", "").split(),
                "remaining": remaining,
                "remaining_label": format_remaining(remaining, language),
                "display_name": full_name,
                "avatar_letter": avatar_letter,
            },
            status_code=status_code,
        )

    def csrf_valid(request: Request, token: str) -> bool:
        return secrets.compare_digest(request.state.session.csrf.encode(), token.encode())

    def fail(request: Request, message: str, status_code: int = 400) -> Response:
        request.state.session.error = message
        request.state.session.notice = ""
        return render(request, status_code)

    async def save_tokens(session: DemoSession, tokens: dict[str, Any], *, require_id: bool = False) -> None:
        claims = await oauth.validated_claims(tokens, require_id=require_id)
        info = await oauth.userinfo(tokens["access_token"])
        if claims and info.get("sub", info.get("id")) != claims["sub"]:
            msg = "Account identifiers in the ID token and userinfo do not match."
            raise OAuthError(msg)
        session.tokens = tokens
        session.claims = claims
        session.userinfo = info
        session.expires_at = time.time() + int(tokens.get("expires_in") or 0)

    @app.get("/")
    async def index(request: Request) -> Response:
        return render(request)

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> FileResponse:
        return FileResponse(ROOT / "static" / "playground.svg", media_type="image/svg+xml")

    @app.post("/login")
    async def login(
        request: Request, csrf_token: Annotated[str, Form()], scopes: Annotated[list[str] | None, Form()] = None
    ) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "This form has expired. Reload the page and try again.", 403)
        if not settings.configured:
            return fail(request, "Configure client_id and client_secret in .env.demo.")
        selected = set(scopes or [])
        if not selected <= {permission[0] for permission in PERMISSIONS}:
            return fail(request, "An unknown permission was requested.")
        requested = ["openid", *(permission[0] for permission in PERMISSIONS if permission[0] in selected)]
        pending = PendingAuthorization(
            secrets.token_urlsafe(32), secrets.token_urlsafe(48), requested, time.monotonic()
        )
        try:
            url = await oauth.authorization_url(pending.state, pending.verifier, requested)
        except OAuthError as exc:
            return fail(request, str(exc))
        session = request.state.session
        session.pending = pending
        session.notice = session.error = ""
        session.event("Sign-in requested · Authorization Code + PKCE S256", category="Authorization", tone="neutral")
        return RedirectResponse(url, status_code=303)

    @app.get("/callback")
    async def callback(request: Request, state: str = "", code: str = "", error: str = "") -> Response:
        session = request.state.session
        pending = session.pending
        if not pending or time.monotonic() - pending.created_at > AUTHORIZATION_TTL:
            session.pending = None
            return fail(request, "The sign-in request has expired or was already used. Start signing in again.")
        if not secrets.compare_digest(pending.state.encode(), state.encode()):
            return fail(request, "State mismatch: this response does not belong to your sign-in request.")
        session.pending = None
        if error:
            session.error = ""
            session.notice = (
                "Access was not granted. You can change permissions and sign in again."
                if error == "access_denied"
                else "FastID did not complete authorization. Sign in again."
            )
            session.event("The user did not grant access", category="Declined", tone="warn")
            return RedirectResponse("/", status_code=303)
        if not code:
            return fail(request, "FastID did not return an authorization code.")
        try:
            tokens = await oauth.token(
                grant_type="authorization_code",
                code=code,
                code_verifier=pending.verifier,
                redirect_uri=settings.redirect_uri,
            )
            await save_tokens(session, tokens, require_id=True)
        except (OAuthError, ValueError, TypeError) as exc:
            return fail(request, str(exc) if isinstance(exc, OAuthError) else "Invalid FastID response.")
        session.requested = pending.scopes
        store.delete(request.state.session_id)
        request.state.session_id, _ = store.create(session)
        session.csrf = secrets.token_urlsafe(32)
        session.error = ""
        session.notice = "Signed in. Only the information you allowed is shown below."
        session.event("Code exchanged for tokens · state and PKCE verified", category="Tokens", tone="accent")
        if session.claims:
            session.event(
                "ID token verified · signature, issuer, audience and expiry",
                category="OIDC verification",
                tone="accent",
            )
        return RedirectResponse("/", status_code=303)

    @app.post("/refresh")
    async def refresh(request: Request, csrf_token: Annotated[str, Form()]) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "CSRF validation failed.", 403)
        session = request.state.session
        if not session.tokens.get("refresh_token"):
            return fail(request, "No refresh token. Request offline_access and grant it on the FastID screen.")
        try:
            tokens = await oauth.token(grant_type="refresh_token", refresh_token=session.tokens["refresh_token"])
            if not tokens.get("refresh_token"):
                tokens["refresh_token"] = session.tokens["refresh_token"]
            await save_tokens(session, tokens)
        except (OAuthError, ValueError, TypeError) as exc:
            return fail(request, str(exc) if isinstance(exc, OAuthError) else "Invalid FastID response.")
        session.error = ""
        session.notice = "Tokens refreshed. Granted permissions are preserved."
        session.event("Refresh Token grant completed", category="Refresh", tone="accent")
        return RedirectResponse("/?view=tokens", status_code=303)

    @app.post("/userinfo")
    async def userinfo(request: Request, csrf_token: Annotated[str, Form()]) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "CSRF validation failed.", 403)
        session = request.state.session
        if not session.tokens.get("access_token"):
            return fail(request, "Sign in with FastID first.")
        try:
            session.userinfo = await oauth.userinfo(session.tokens["access_token"])
        except OAuthError as exc:
            return fail(request, str(exc))
        session.error = ""
        session.notice = "Account information retrieved again from /userinfo."
        session.event("Called /userinfo with the access token", category="API UserInfo", tone="neutral")
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    async def logout(request: Request, csrf_token: Annotated[str, Form()]) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "CSRF validation failed.", 403)
        store.delete(request.state.session_id)
        request.state.session_id, session = store.create()
        session.notice = (
            "Signed out of the demo. Your FastID session and previously issued tokens have not been revoked."
        )
        return RedirectResponse("/", status_code=303)

    return app


app = create_app()
