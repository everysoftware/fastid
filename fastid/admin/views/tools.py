import datetime
import json
import secrets
from typing import Any
from uuid import UUID

import anyio.to_thread
import jwt
from sqladmin import BaseView as SQLAdminBaseView
from sqladmin import expose
from sqladmin.authentication import login_required
from sqlalchemy import select
from starlette.requests import Request
from starlette.responses import RedirectResponse, Response

from fastid.auth.dependencies import cookie_transport
from fastid.auth.models import User
from fastid.auth.server import get_server_url
from fastid.core.config import core_settings
from fastid.core.i18n import translate
from fastid.database.models import App
from fastid.security.crypto import crypt_ctx
from fastid.security.exceptions import JWTError
from fastid.security.jwt import jwt_backend
from fastid.security.schemas import JWTPayload

ALLOWED_TABS = {"register", "token", "impersonate"}
ALLOWED_SCOPES = ("openid", "email", "name", "offline_access", "admin")
ALLOWED_IMPERSONATE_TARGETS = {"/profile", "/settings", "/"}
MIN_TTL_SECONDS = 60
MAX_TTL_SECONDS = 30 * 24 * 3600


def get_admin_csrf(request: Request) -> str:
    token = request.session.get("admin_csrf")
    if not isinstance(token, str) or not token:
        token = secrets.token_urlsafe(32)
        request.session["admin_csrf"] = token
    return token


def is_valid_csrf(request: Request, submitted: str) -> bool:
    expected = request.session.get("admin_csrf")
    if not isinstance(expected, str) or not expected:
        return False
    return secrets.compare_digest(expected.encode(), submitted.encode())


async def resolve_current_browser_user(request: Request, session_maker: Any) -> User | None:
    token = cookie_transport.get_token(request)
    if not token:
        return None
    server_url = await get_server_url(request, core_settings)
    try:
        payload = jwt_backend.validate("access", token, issuer=server_url)
    except JWTError:
        return None
    if payload.oauth_client_id is not None or not payload.sub:
        return None
    try:
        user_id = UUID(payload.sub)
    except ValueError:
        return None
    async with session_maker() as session:
        result = await session.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()  # type: ignore[no-any-return]


def _serialize_claims(claims: dict[str, Any]) -> str:
    formatted: dict[str, Any] = {}
    for key, value in claims.items():
        if isinstance(value, datetime.datetime):
            formatted[key] = int(value.timestamp())
        else:
            formatted[key] = value
    return json.dumps(formatted, indent=2, ensure_ascii=False)


class UserToolsView(SQLAdminBaseView):
    name = "User Tools"
    icon = "fa-solid fa-user-shield"
    category = "Entities"
    category_icon = "fa-solid fa-cloud"

    async def _load_catalog(self, selected_user_id: str) -> tuple[list[User], list[App], User | None]:
        async with self._admin_ref.session_maker() as session:
            users_result = await session.execute(select(User).order_by(User.created_at.desc()).limit(200))
            users = list(users_result.scalars().all())

            selected_user: User | None = None
            if selected_user_id:
                try:
                    uid = UUID(selected_user_id)
                except ValueError:
                    uid = None
                if uid is not None:
                    selected_user = next((u for u in users if u.id == uid), None)
                    if selected_user is None:
                        extra = await session.execute(select(User).where(User.id == uid))
                        selected_user = extra.scalar_one_or_none()
                        if selected_user is not None:
                            users.insert(0, selected_user)

            apps_result = await session.execute(select(App).order_by(App.name.asc()).limit(100))
            apps = list(apps_result.scalars().all())
            return users, apps, selected_user

    @expose("/user-tools", methods=["GET", "POST"], identity="user_tools")
    @login_required
    async def user_tools(self, request: Request) -> Response:  # noqa: PLR0915
        tab = request.query_params.get("tab", "register")
        if tab not in ALLOWED_TABS:
            tab = "register"
        selected_user_id = request.query_params.get("user_id", "").strip()

        error = ""
        success = ""
        created_user: User | None = None
        generated_token: dict[str, Any] | None = None
        form_values: dict[str, Any] = {
            "first_name": "",
            "last_name": "",
            "email": "",
            "is_active": True,
            "is_verified": True,
            "is_superuser": False,
            "token_type": "access",
            "ttl_seconds": str(jwt_backend.get_lifetime("access") or 3600),
            "app_client_id": "",
            "scopes": ["openid", "email", "name"],
            "next_path": "/profile",
        }

        if request.method == "POST":
            form = await request.form()
            action_name = str(form.get("action", "")).strip()
            csrf_token = str(form.get("csrf_token", ""))

            if not is_valid_csrf(request, csrf_token):
                users, apps, selected_user = await self._load_catalog(selected_user_id)
                browser_user = await resolve_current_browser_user(request, self._admin_ref.session_maker)
                return await self._render(
                    request,
                    tab=tab,
                    users=users,
                    apps=apps,
                    selected_user=selected_user,
                    browser_user=browser_user,
                    error=translate("Session CSRF token expired. Reload the page and try again."),
                    success="",
                    created_user=None,
                    generated_token=None,
                    form_values=form_values,
                    status_code=403,
                )

            if action_name == "stop_impersonation":
                response = RedirectResponse(
                    f"{request.url_for('admin:view-user_tools')}?tab=impersonate",
                    status_code=303,
                )
                cookie_transport.delete_token(response)
                return response

            if action_name == "register":
                tab = "register"
                first_name = str(form.get("first_name", "")).strip()
                last_name = str(form.get("last_name", "")).strip() or None
                email = str(form.get("email", "")).strip()
                password = str(form.get("password", ""))
                confirm_password = str(form.get("confirm_password", ""))
                is_active = form.get("is_active") == "on"
                is_verified = form.get("is_verified") == "on"
                is_superuser = form.get("is_superuser") == "on"
                form_values.update(
                    {
                        "first_name": first_name,
                        "last_name": last_name or "",
                        "email": email,
                        "is_active": is_active,
                        "is_verified": is_verified,
                        "is_superuser": is_superuser,
                    }
                )
                created_user, error = await self._handle_register(
                    first_name=first_name,
                    last_name=last_name,
                    email=email,
                    password=password,
                    confirm_password=confirm_password,
                    is_active=is_active,
                    is_verified=is_verified,
                    is_superuser=is_superuser,
                )
                if created_user is not None:
                    selected_user_id = str(created_user.id)
                    success = translate(
                        "User %(name)s (%(email)s) has been registered.",
                        name=created_user.display_name,
                        email=created_user.email,
                    )
                    form_values.update({"first_name": "", "last_name": "", "email": ""})

            elif action_name == "token":
                tab = "token"
                selected_user_id = str(form.get("user_id", "")).strip()
                token_type = str(form.get("token_type", "access")).strip()
                app_client_id = str(form.get("app_client_id", "")).strip()
                ttl_raw = str(form.get("ttl_seconds", "")).strip()
                raw_scopes = [str(s) for s in form.getlist("scopes")]
                form_values.update(
                    {
                        "token_type": token_type,
                        "app_client_id": app_client_id,
                        "ttl_seconds": ttl_raw or str(jwt_backend.get_lifetime("access") or 3600),
                        "scopes": raw_scopes,
                    }
                )
                generated_token, error = await self._handle_generate_token(
                    request=request,
                    user_id_raw=selected_user_id,
                    token_type=token_type,
                    app_client_id=app_client_id,
                    ttl_raw=ttl_raw,
                    raw_scopes=raw_scopes,
                )
                if generated_token is not None:
                    success = translate("Signed JWT token generated. Copy it now - it is not stored on the server.")

            elif action_name == "impersonate":
                tab = "impersonate"
                selected_user_id = str(form.get("user_id", "")).strip()
                next_path = str(form.get("next_path", "/profile")).strip()
                if next_path not in ALLOWED_IMPERSONATE_TARGETS:
                    next_path = "/profile"
                form_values["next_path"] = next_path
                impersonate_response, error = await self._handle_impersonate(
                    request=request,
                    user_id_raw=selected_user_id,
                    next_path=next_path,
                )
                if impersonate_response is not None:
                    return impersonate_response

        users, apps, selected_user = await self._load_catalog(selected_user_id)
        if selected_user is None and users and tab in {"token", "impersonate"}:
            selected_user = users[0]
        browser_user = await resolve_current_browser_user(request, self._admin_ref.session_maker)
        return await self._render(
            request,
            tab=tab,
            users=users,
            apps=apps,
            selected_user=selected_user,
            browser_user=browser_user,
            error=error,
            success=success,
            created_user=created_user,
            generated_token=generated_token,
            form_values=form_values,
        )

    async def _render(  # noqa: PLR0913
        self,
        request: Request,
        *,
        tab: str,
        users: list[User],
        apps: list[App],
        selected_user: User | None,
        browser_user: User | None,
        error: str,
        success: str,
        created_user: User | None,
        generated_token: dict[str, Any] | None,
        form_values: dict[str, Any],
        status_code: int = 200,
    ) -> Response:
        response = await self.templates.TemplateResponse(
            request,
            "sqladmin/user_tools.html",
            {
                "title": "User Tools",
                "subtitle": "Register users, generate signed JWT tokens, and impersonate accounts",
                "tab": tab,
                "users": users,
                "apps": apps,
                "selected_user": selected_user,
                "browser_user": browser_user,
                "csrf_token": get_admin_csrf(request),
                "allowed_scopes": ALLOWED_SCOPES,
                "error": error,
                "success": success,
                "created_user": created_user,
                "generated_token": generated_token,
                "form_values": form_values,
            },
            status_code=status_code,
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    async def _handle_register(  # noqa: PLR0913
        self,
        *,
        first_name: str,
        last_name: str | None,
        email: str,
        password: str,
        confirm_password: str,
        is_active: bool,
        is_verified: bool,
        is_superuser: bool,
    ) -> tuple[User | None, str]:
        if not first_name:
            return None, translate("First name is required.")
        if not email or "@" not in email or "." not in email.split("@", 1)[-1]:
            return None, translate("Please enter a valid email address.")
        if not password:
            return None, translate("Password is required.")
        if password != confirm_password:
            return None, translate("Passwords do not match.")

        async with self._admin_ref.session_maker() as session:
            existing = (await session.execute(select(User.id).where(User.email == email))).scalar_one_or_none()
            if existing is not None:
                return None, f"A user with email '{email}' already exists."

            hashed = await anyio.to_thread.run_sync(crypt_ctx.hash, password)
            user = User(
                first_name=first_name,
                last_name=last_name,
                email=email,
                hashed_password=hashed,
                is_active=is_active,
                is_verified=is_verified,
                is_superuser=is_superuser,
            )
            session.add(user)
            await session.commit()
            await session.refresh(user)
            return user, ""

    async def _handle_generate_token(  # noqa: PLR0911, PLR0912, PLR0913
        self,
        *,
        request: Request,
        user_id_raw: str,
        token_type: str,
        app_client_id: str,
        ttl_raw: str,
        raw_scopes: list[str],
    ) -> tuple[dict[str, Any] | None, str]:
        if token_type not in {"access", "oauth_access", "id", "refresh"}:
            return None, translate("Unsupported token type.")

        try:
            user_id = UUID(user_id_raw)
        except ValueError:
            return None, translate("Select a valid user.")

        scopes = [s for s in ALLOWED_SCOPES if s in set(raw_scopes)]
        if not scopes:
            scopes = ["openid"]

        backend_type = "access" if token_type in {"access", "oauth_access"} else token_type
        default_ttl = jwt_backend.get_lifetime(backend_type) or 3600
        if ttl_raw:
            try:
                ttl_seconds = int(ttl_raw)
            except ValueError:
                return None, translate("TTL must be a number of seconds.")
            if not (MIN_TTL_SECONDS <= ttl_seconds <= MAX_TTL_SECONDS):
                return None, f"TTL must be between {MIN_TTL_SECONDS} and {MAX_TTL_SECONDS} seconds."
        else:
            ttl_seconds = default_ttl

        async with self._admin_ref.session_maker() as session:
            user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
            if user is None:
                return None, translate("Selected user was not found.")

            app_obj: App | None = None
            if app_client_id:
                app_obj = (
                    await session.execute(select(App).where(App.client_id == app_client_id))
                ).scalar_one_or_none()
                if app_obj is None:
                    return None, translate("Selected OAuth application was not found.")

        if "admin" in scopes and not user.is_superuser:
            return None, translate("The 'admin' scope can only be granted to a superuser.")

        if token_type == "oauth_access" and app_obj is None:  # noqa: S105
            return None, translate("Select an OAuth application for a delegated OAuth access token.")

        scope_str = " ".join(scopes)
        server_url = await get_server_url(request, core_settings)
        expires_in = datetime.timedelta(seconds=ttl_seconds)

        if token_type == "id":  # noqa: S105
            payload = JWTPayload(
                sub=str(user.id),
                aud=app_obj.client_id if app_obj else server_url,
                name=user.display_name if "name" in scopes else None,
                given_name=user.first_name if "name" in scopes else None,
                family_name=user.last_name if "name" in scopes else None,
                email=user.email if "email" in scopes else None,
                email_verified=user.is_verified if "email" in scopes else None,
            )
        else:
            oauth_client_id = app_obj.client_id if (app_obj is not None and token_type != "access") else None  # noqa: S105
            payload = JWTPayload(
                sub=str(user.id),
                scope=scope_str,
                oauth_client_id=oauth_client_id,
            )

        token, claims = await jwt_backend.create_async(
            backend_type,
            payload,
            issuer=server_url,
            expires_in=expires_in,
        )
        header = jwt.get_unverified_header(token)
        exp_dt = claims.get("exp")
        exp_label = exp_dt.strftime("%Y-%m-%d %H:%M:%S UTC") if isinstance(exp_dt, datetime.datetime) else "-"

        return (
            {
                "token": token,
                "token_type": token_type,
                "algorithm": header.get("alg", "HS256"),
                "expires_at": exp_label,
                "ttl_seconds": ttl_seconds,
                "user": user,
                "app": app_obj,
                "scope": scope_str,
                "claims_json": _serialize_claims(claims),
                "header_json": json.dumps(header, indent=2),
            },
            "",
        )

    async def _handle_impersonate(
        self,
        *,
        request: Request,
        user_id_raw: str,
        next_path: str,
    ) -> tuple[Response | None, str]:
        try:
            user_id = UUID(user_id_raw)
        except ValueError:
            return None, translate("Select a valid user.")

        async with self._admin_ref.session_maker() as session:
            user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
            if user is None:
                return None, translate("Selected user was not found.")
            if not user.is_active:
                return None, translate("Cannot impersonate an inactive user. Enable the account first.")

        scopes = ["openid", "email", "name"]
        if user.is_superuser:
            scopes.append("admin")
        server_url = await get_server_url(request, core_settings)
        token, _ = await jwt_backend.create_async(
            "access",
            JWTPayload(sub=str(user.id), scope=" ".join(scopes)),
            issuer=server_url,
        )
        response = RedirectResponse(next_path, status_code=303)
        cookie_transport.set_token(response, token)
        return response, ""
