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
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from examples.demo.config import DemoSettings
from examples.demo.oauth import OAuthClient, OAuthError
from examples.demo.sessions import DemoSession, PendingAuthorization, SessionStore

AUTHORIZATION_TTL = 600
ROOT = Path(__file__).parent
COOKIE = "fastid_demo"
PERMISSIONS = [
    ("email", "Электронная почта", "Адрес и статус подтверждения email", "mail"),
    ("name", "Имя и фамилия", "Имя для персонального приветствия", "user"),
    ("offline_access", "Доступ без присутствия", "Refresh token для продления сессии", "refresh"),
]


def format_remaining(seconds: int | None) -> str:
    if seconds is None:
        return "-"
    if seconds <= 0:
        return "Истёк"
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours} ч {minutes} мин"
    if minutes:
        return f"{minutes} мин {secs} с"
    return f"{secs} с"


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
                    decoded[name] = {"info": "Непрозрачный токен: claims недоступны"}
        remaining = max(0, int(session.expires_at - time.time())) if session.expires_at else None
        first_name = session.userinfo.get("first_name") or ""
        last_name = session.userinfo.get("last_name") or ""
        full_name = f"{first_name} {last_name}".strip() or session.claims.get("name") or "Аккаунт FastID"
        avatar_letter = (first_name or session.userinfo.get("email") or full_name or "U")[:1].upper()
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "view": view,
                "error": error,
                "notice": notice,
                "settings": settings,
                "provider_host": provider.netloc,
                "session": session,
                "permissions": PERMISSIONS,
                "metadata": oauth.document,
                "decoded": decoded,
                "granted": session.tokens.get("scope", "").split(),
                "remaining": remaining,
                "remaining_label": format_remaining(remaining),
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
            msg = "Идентификаторы аккаунта в ID token и userinfo не совпали."
            raise OAuthError(msg)
        session.tokens = tokens
        session.claims = claims
        session.userinfo = info
        session.expires_at = time.time() + int(tokens.get("expires_in") or 0)

    @app.get("/")
    async def index(request: Request) -> Response:
        return render(request)

    @app.post("/login")
    async def login(
        request: Request, csrf_token: Annotated[str, Form()], scopes: Annotated[list[str] | None, Form()] = None
    ) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "Форма устарела. Обновите страницу и попробуйте снова.", 403)
        if not settings.configured:
            return fail(request, "Настройте client_id и client_secret в .env.demo.")
        selected = set(scopes or [])
        if not selected <= {permission[0] for permission in PERMISSIONS}:
            return fail(request, "Запрошено неизвестное разрешение.")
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
        session.event("Запрошен вход · Authorization Code + PKCE S256", category="Авторизация", tone="neutral")
        return RedirectResponse(url, status_code=303)

    @app.get("/callback")
    async def callback(request: Request, state: str = "", code: str = "", error: str = "") -> Response:
        session = request.state.session
        pending = session.pending
        if not pending or time.monotonic() - pending.created_at > AUTHORIZATION_TTL:
            session.pending = None
            return fail(request, "Запрос входа истёк или уже использован. Начните вход заново.")
        if not secrets.compare_digest(pending.state.encode(), state.encode()):
            return fail(request, "Не совпал state: ответ не относится к вашему запросу входа.")
        session.pending = None
        if error:
            session.error = ""
            session.notice = (
                "Доступ не предоставлен. Вы можете изменить разрешения и повторить вход."
                if error == "access_denied"
                else "FastID не завершил авторизацию. Повторите вход."
            )
            session.event("Пользователь не предоставил доступ", category="Отказ", tone="warn")
            return RedirectResponse("/", status_code=303)
        if not code:
            return fail(request, "FastID не передал код авторизации.")
        try:
            tokens = await oauth.token(
                grant_type="authorization_code",
                code=code,
                code_verifier=pending.verifier,
                redirect_uri=settings.redirect_uri,
            )
            await save_tokens(session, tokens, require_id=True)
        except (OAuthError, ValueError, TypeError) as exc:
            return fail(request, str(exc) if isinstance(exc, OAuthError) else "Некорректный ответ FastID.")
        session.requested = pending.scopes
        store.delete(request.state.session_id)
        request.state.session_id, _ = store.create(session)
        session.csrf = secrets.token_urlsafe(32)
        session.error = ""
        session.notice = "Вход выполнен. Ниже - только данные, доступ к которым вы предоставили."
        session.event("Код обменян на токены · state и PKCE проверены", category="Токены", tone="accent")
        if session.claims:
            session.event(
                "ID token проверен · подпись, issuer, audience и срок действия",
                category="Проверка OIDC",
                tone="accent",
            )
        return RedirectResponse("/", status_code=303)

    @app.post("/refresh")
    async def refresh(request: Request, csrf_token: Annotated[str, Form()]) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "Проверка CSRF не пройдена.", 403)
        session = request.state.session
        if not session.tokens.get("refresh_token"):
            return fail(request, "Нет refresh token. Запросите offline_access и разрешите его на экране FastID.")
        try:
            tokens = await oauth.token(grant_type="refresh_token", refresh_token=session.tokens["refresh_token"])
            if not tokens.get("refresh_token"):
                tokens["refresh_token"] = session.tokens["refresh_token"]
            await save_tokens(session, tokens)
        except (OAuthError, ValueError, TypeError) as exc:
            return fail(request, str(exc) if isinstance(exc, OAuthError) else "Некорректный ответ FastID.")
        session.error = ""
        session.notice = "Токены обновлены. Предоставленные права сохранились."
        session.event("Выполнен Refresh Token grant", category="Обновление", tone="accent")
        return RedirectResponse("/?view=tokens", status_code=303)

    @app.post("/userinfo")
    async def userinfo(request: Request, csrf_token: Annotated[str, Form()]) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "Проверка CSRF не пройдена.", 403)
        session = request.state.session
        if not session.tokens.get("access_token"):
            return fail(request, "Сначала войдите через FastID.")
        try:
            session.userinfo = await oauth.userinfo(session.tokens["access_token"])
        except OAuthError as exc:
            return fail(request, str(exc))
        session.error = ""
        session.notice = "Данные аккаунта получены заново из /userinfo."
        session.event("Вызван /userinfo с access token", category="API UserInfo", tone="neutral")
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    async def logout(request: Request, csrf_token: Annotated[str, Form()]) -> Response:
        if not csrf_valid(request, csrf_token):
            return fail(request, "Проверка CSRF не пройдена.", 403)
        store.delete(request.state.session_id)
        request.state.session_id, session = store.create()
        session.notice = "Вы вышли из демо. Сессия FastID и ранее выданные токены не отозваны."
        return RedirectResponse("/", status_code=303)

    return app


app = create_app()
