from typing import Any

from fastapi import APIRouter, FastAPI
from starlette.middleware.sessions import SessionMiddleware
from starlette.staticfiles import StaticFiles

from fastid.auth.config import auth_settings
from fastid.core.assets import get_assets_version
from fastid.core.base import AppFactory
from fastid.core.config import branding_settings, core_settings
from fastid.core.i18n import LocaleMiddleware, get_locale, js_catalog, translate
from fastid.frontend.exceptions import add_exception_handlers
from fastid.frontend.router import pwa_router
from fastid.frontend.router import router as pages_router
from fastid.frontend.templating import templates
from fastid.settings.utils import runtime_settings

routers = [pwa_router, pages_router]


class FrontendAppFactory(AppFactory):
    name = "frontend"

    def __init__(
        self,
        *,
        title: str = "FastID Frontend",
        base_url: str = "/",
        static_url: str = "/static",
        favicon_url: str = "/static/assets/favicon.png",
        logo_url: str = "/static/assets/logo.png",
        **fastapi_kwargs: Any,
    ) -> None:
        self.title = title
        self.base_url = base_url
        self.favicon_url = favicon_url
        self.logo_url = logo_url
        self.static_url = static_url
        self.fastapi_kwargs = fastapi_kwargs

    def create(self) -> FastAPI:
        self._set_templates_env()
        app = FastAPI(title=self.title, **self.fastapi_kwargs)
        app.mount(self.static_url, StaticFiles(directory="static"), name="static")
        add_exception_handlers(app)
        app.add_middleware(
            SessionMiddleware,
            secret_key=str(auth_settings.jwt_key.read_text()),
            session_cookie="fastidsession",
        )
        app.add_middleware(LocaleMiddleware)
        main_router = APIRouter()
        for router in routers:
            main_router.include_router(router)
        app.include_router(main_router)
        return app

    def _set_templates_env(self) -> None:
        templates.env.globals["app_title"] = branding_settings.title
        templates.env.globals["get_branding_title"] = runtime_settings.get_branding_title
        templates.env.globals["get_auth_policy"] = runtime_settings.get_auth_policy
        templates.env.globals["get_appearance"] = runtime_settings.get_appearance_context
        templates.env.globals["favicon_url"] = self.favicon_url
        templates.env.globals["logo_url"] = self.logo_url
        templates.env.globals["api_path"] = core_settings.api_path
        templates.env.globals["asset_v"] = get_assets_version()

        templates.env.globals["_"] = translate
        templates.env.globals["get_locale"] = get_locale
        templates.env.globals["js_catalog"] = js_catalog
