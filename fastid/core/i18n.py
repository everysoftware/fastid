"""Легковесная локализация: каталоги переводов в JSON, ключ - английский исходный текст."""

import json
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from fastid.core.config import core_settings

LOCALES_DIR = Path(__file__).resolve().parent.parent / "locales"
SUPPORTED_LOCALES: tuple[str, ...] = ("en", "ru")
LOCALE_COOKIE = "lang"
LOCALE_QUERY_PARAM = "lang"
COOKIE_MAX_AGE = 60 * 60 * 24 * 365


def _load_catalogs() -> dict[str, dict[str, str]]:
    catalogs: dict[str, dict[str, str]] = {}
    for locale in SUPPORTED_LOCALES:
        path = LOCALES_DIR / f"{locale}.json"
        catalogs[locale] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    return catalogs


CATALOGS = _load_catalogs()
DEFAULT_LOCALE = core_settings.default_locale if core_settings.default_locale in SUPPORTED_LOCALES else "en"
_current_locale: ContextVar[str] = ContextVar("fastid_locale", default=DEFAULT_LOCALE)


def get_default_locale() -> str:
    from fastid.settings.utils import runtime_settings

    locale = runtime_settings.get_default_locale()
    return locale if locale in SUPPORTED_LOCALES else DEFAULT_LOCALE


def get_locale() -> str:
    return _current_locale.get()


def set_locale(locale: str) -> None:
    _current_locale.set(locale if locale in SUPPORTED_LOCALES else get_default_locale())


def normalize_locale(value: str | None) -> str | None:
    if not value:
        return None
    short = value.strip().lower().replace("_", "-").split("-")[0]
    return short if short in SUPPORTED_LOCALES else None


def parse_accept_language(header: str | None) -> str | None:
    if not header:
        return None
    candidates: list[tuple[float, str]] = []
    for part in header.split(","):
        lang, _, params = part.strip().partition(";")
        quality = 1.0
        if params.strip().startswith("q="):
            try:
                quality = float(params.strip()[2:])
            except ValueError:
                quality = 0.0
        locale = normalize_locale(lang)
        if locale and quality > 0:
            candidates.append((quality, locale))
    if not candidates:
        return None
    return max(candidates, key=lambda c: c[0])[1]


def translate(message: str, locale: str | None = None, **params: Any) -> str:
    """Перевести строку; при отсутствии перевода вернуть исходный английский текст."""
    catalog = CATALOGS.get(locale or get_locale(), {})
    text = catalog.get(message, message)
    return text % params if params else text


def js_catalog(locale: str | None = None) -> dict[str, str]:
    return CATALOGS.get(locale or get_locale(), {})


class LocaleMiddleware:
    """Определяет язык: ?lang=, затем cookie, затем Accept-Language, затем язык по умолчанию."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope)
        from_query = normalize_locale(request.query_params.get(LOCALE_QUERY_PARAM))
        locale = (
            from_query
            or normalize_locale(request.cookies.get(LOCALE_COOKIE))
            or parse_accept_language(request.headers.get("accept-language"))
            or get_default_locale()
        )
        token = _current_locale.set(locale)

        async def send_wrapper(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                headers.append((b"content-language", locale.encode()))
                if from_query:
                    cookie = f"{LOCALE_COOKIE}={locale}; Path=/; Max-Age={COOKIE_MAX_AGE}; SameSite=Lax"
                    headers.append((b"set-cookie", cookie.encode()))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            _current_locale.reset(token)
