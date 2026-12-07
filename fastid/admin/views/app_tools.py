import datetime
import json
import re
import secrets
import unicodedata
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

import jwt
from pydantic import ValidationError
from sqladmin import BaseView as SQLAdminBaseView
from sqladmin import expose
from sqladmin.authentication import login_required
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request
from starlette.responses import Response

from fastid.admin.views.tools import MAX_TTL_SECONDS, MIN_TTL_SECONDS, _serialize_claims, get_admin_csrf, is_valid_csrf
from fastid.apps.schemas import AppCreate
from fastid.auth.server import get_server_url
from fastid.cache.dependencies import create_cache
from fastid.core.config import core_settings
from fastid.core.i18n import translate
from fastid.database.models import App
from fastid.security.jwt import jwt_backend
from fastid.security.schemas import JWTPayload

APP_TABS = {"register", "token", "rotate"}
REGISTER_FIELDS = (
    "name",
    "slug",
    "redirect_uris",
    "logo_url",
    "description",
    "homepage_url",
    "privacy_policy_url",
    "terms_of_service_url",
)


CYRILLIC_SLUG = str.maketrans(
    dict(
        zip(
            "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
            (
                "a",
                "b",
                "v",
                "g",
                "d",
                "e",
                "e",
                "zh",
                "z",
                "i",
                "y",
                "k",
                "l",
                "m",
                "n",
                "o",
                "p",
                "r",
                "s",
                "t",
                "u",
                "f",
                "kh",
                "ts",
                "ch",
                "sh",
                "shch",
                "",
                "y",
                "",
                "e",
                "yu",
                "ya",
            ),
            strict=True,
        )
    )
)


def _app_slug(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name.lower().translate(CYRILLIC_SLUG))
    ascii_name = normalized.encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-") or "app"


def _valid_redirects(value: str) -> bool:
    for uri in value.split(";"):
        if not uri or any(char.isspace() for char in uri):
            return False
        try:
            parsed = urlsplit(uri)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):
                return False
            if parsed.fragment or "#" in uri or "\\" in uri:
                return False
            _ = parsed.port
        except ValueError:
            return False
    return True


class AppToolsView(SQLAdminBaseView):
    name = "App Tools"
    icon = "fa-solid fa-screwdriver-wrench"
    category = "Settings"
    category_icon = "fa-solid fa-star"

    async def _load_catalog(self, app_id_raw: str) -> tuple[list[App], App | None]:
        async with self._admin_ref.session_maker() as session:
            result = await session.execute(select(App).order_by(App.name).limit(200))
            apps = list(result.scalars().all())
            selected = None
            try:
                app_id = UUID(app_id_raw)
            except ValueError:
                app_id = None
            if app_id is not None:
                selected = next((app for app in apps if app.id == app_id), None)
                if selected is None:
                    selected = (await session.execute(select(App).where(App.id == app_id))).scalar_one_or_none()
                    if selected is not None:
                        apps.insert(0, selected)
            return apps, selected

    @expose("/app-tools", methods=["GET", "POST"], identity="app_tools")
    @login_required
    async def app_tools(self, request: Request) -> Response:  # noqa: PLR0912
        tab = request.query_params.get("tab", "register")
        if tab not in APP_TABS:
            tab = "register"
        app_id = request.query_params.get("app_id", "").strip()
        values: dict[str, Any] = dict.fromkeys(REGISTER_FIELDS, "")
        values.update(
            auto_slug=True, is_active=True, ttl_seconds=str(jwt_backend.get_lifetime("access") or 3600), scope=""
        )
        created_app = rotated_app = generated_token = None
        error = success = ""
        status_code = 200
        if request.method == "POST":
            form = await request.form()
            if not is_valid_csrf(request, str(form.get("csrf_token", ""))):
                error = translate("Session CSRF token expired. Reload the page and try again.")
                status_code = 403
            else:
                action_name = str(form.get("action", "")).strip()
                if action_name in APP_TABS:
                    tab = action_name
                if action_name == "register":
                    values.update(
                        {
                            key: str(form.get(key, "")) if key == "redirect_uris" else str(form.get(key, "")).strip()
                            for key in REGISTER_FIELDS
                        }
                    )
                    values["is_active"] = form.get("is_active") == "on"
                    values["auto_slug"] = not values["slug"] or (
                        form.get("auto_slug") == "on" and values["slug"] == _app_slug(values["name"])
                    )
                    created_app, error = await self._register(values)
                    if created_app is not None:
                        app_id = str(created_app.id)
                        success = translate("OAuth application registered. Copy its credentials now.")
                elif action_name == "token":
                    app_id = str(form.get("app_id", "")).strip()
                    values.update(
                        ttl_seconds=str(form.get("ttl_seconds", "")).strip(), scope=str(form.get("scope", "")).strip()
                    )
                    generated_token, error = await self._generate_token(request, app_id, values)
                    if generated_token is not None:
                        success = translate("Signed JWT token generated. Copy it now - it is not stored on the server.")
                elif action_name == "rotate":
                    app_id = str(form.get("app_id", "")).strip()
                    if form.get("confirm_rotation") != "on":
                        error = translate("Confirm client secret rotation before continuing.")
                    else:
                        rotated_app, error = await self._rotate(app_id)
                        if rotated_app is not None:
                            success = translate(
                                "Client secret rotated. Copy the new secret now; the old secret no longer works."
                            )
                else:
                    error = translate("Unsupported action.")
        apps, selected_app = await self._load_catalog(app_id)
        if not app_id and apps and tab in {"token", "rotate"}:
            selected_app = apps[0]
        response = await self.templates.TemplateResponse(
            request,
            "sqladmin/app_tools.html",
            {
                "title": "App Tools",
                "subtitle": "OAuth application registration, JWT issuance and credential rotation",
                "tab": tab,
                "apps": apps,
                "selected_app": selected_app,
                "csrf_token": get_admin_csrf(request),
                "error": error,
                "success": success,
                "created_app": created_app,
                "rotated_app": rotated_app,
                "generated_token": generated_token,
                "form_values": values,
            },
            status_code=status_code,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    async def _register(self, values: dict[str, Any]) -> tuple[App | None, str]:
        if not values["name"]:
            return None, translate("Application name is required.")
        if values["auto_slug"]:
            values["slug"] = _app_slug(values["name"])
        if values["redirect_uris"] and not _valid_redirects(values["redirect_uris"]):
            return None, translate("Enter absolute HTTP(S) redirect URIs without credentials or fragments.")
        try:
            dto = AppCreate.model_validate(
                {
                    **{key: values[key] for key in ("name", "slug", "redirect_uris", "is_active")},
                    **{
                        key: values[key] or None
                        for key in REGISTER_FIELDS
                        if key in AppCreate.model_fields and key not in {"name", "slug", "redirect_uris"}
                    },
                }
            )
        except ValidationError:
            return None, translate("Please enter valid application URLs.")
        app = App(
            **dto.model_dump(exclude={"client_id", "client_secret"}),
            client_id=secrets.token_urlsafe(32),
            client_secret=secrets.token_urlsafe(32),
        )
        async with self._admin_ref.session_maker() as session:
            if values["auto_slug"]:
                base_slug = app.slug
                suffix = 2
                while (await session.execute(select(App.id).where(App.slug == app.slug))).scalar_one_or_none():
                    app.slug = f"{base_slug}-{suffix}"
                    suffix += 1
                values["slug"] = app.slug
            session.add(app)
            try:
                await session.commit()
            except IntegrityError:
                await session.rollback()
                return None, translate("An application with this slug or client ID already exists.")
            await session.refresh(app)
        return app, ""

    async def _generate_token(
        self, request: Request, app_id_raw: str, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        _, app = await self._load_catalog(app_id_raw)
        if app is None:
            return None, translate("Select a valid OAuth application.")
        if not app.is_active:
            return None, translate("Cannot generate a token for an inactive application.")
        try:
            ttl = int(values["ttl_seconds"] or jwt_backend.get_lifetime("access") or 3600)
        except ValueError:
            return None, translate("TTL must be a number of seconds.")
        if not MIN_TTL_SECONDS <= ttl <= MAX_TTL_SECONDS:
            return None, translate(
                "TTL must be between %(minimum)s and %(maximum)s seconds.",
                minimum=MIN_TTL_SECONDS,
                maximum=MAX_TTL_SECONDS,
            )
        token, claims = await jwt_backend.create_async(
            "access",
            JWTPayload(sub=str(app.id), scope=values["scope"]),
            issuer=await get_server_url(request, core_settings),
            expires_in=datetime.timedelta(seconds=ttl),
        )
        header = jwt.get_unverified_header(token)
        expiration = claims.get("exp")
        return {
            "token": token,
            "claims_json": _serialize_claims(claims),
            "header_json": json.dumps(header, indent=2),
            "algorithm": header.get("alg"),
            "expires_at": expiration.strftime("%Y-%m-%d %H:%M:%S UTC")
            if isinstance(expiration, datetime.datetime)
            else "-",
            "ttl_seconds": ttl,
            "app": app,
            "scope": values["scope"],
        }, ""

    async def _rotate(self, app_id_raw: str) -> tuple[App | None, str]:
        try:
            app_id = UUID(app_id_raw)
        except ValueError:
            return None, translate("Select a valid OAuth application.")
        async with self._admin_ref.session_maker() as session:
            app = (await session.execute(select(App).where(App.id == app_id).with_for_update())).scalar_one_or_none()
            if app is None:
                return None, translate("Select a valid OAuth application.")
            app.client_secret = secrets.token_urlsafe(32)
            await session.commit()
            await session.refresh(app)
        await create_cache().invalidate(f"apps:{app.client_id}")
        return app, ""
