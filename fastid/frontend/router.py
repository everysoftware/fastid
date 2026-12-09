from typing import Annotated, Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse

from fastid.auth.dependencies import PasskeyDep, TOTPDep, cookie_transport
from fastid.auth.grants import AuthorizationCodeGrant
from fastid.auth.models import User
from fastid.auth.schemas import JWKS, DiscoveryDocument, OAuth2ConsentRequest
from fastid.auth.server import ServerURLDep
from fastid.cache.dependencies import CacheDep
from fastid.core.config import core_settings
from fastid.core.urls import join_url_path
from fastid.frontend.dependencies import (
    get_user,
    get_user_or_none,
    is_action_verified,
    valid_consent,
)
from fastid.frontend.openid import get_discovery_document, jwks
from fastid.frontend.pwa import build_service_worker, build_web_manifest
from fastid.frontend.templating import templates
from fastid.frontend.utils import (
    ACTION_REDIRECT_PATHS,
    BACKGROUND_SLUGS,
    build_background_asset_response,
    consent_headers,
    consume_consent_submission,
    create_consent_session,
)
from fastid.notify.schemas import UserAction
from fastid.oauth.dependencies import OAuthAccountsDep
from fastid.oauth.metadata import ProvidersMetaDep
from fastid.settings.dependencies import SystemSettingsDep
from fastid.settings.utils import runtime_settings

router = APIRouter(dependencies=[Depends(get_user_or_none)])
pwa_router = APIRouter()


@pwa_router.get("/manifest.webmanifest", include_in_schema=False)
async def web_manifest() -> Response:
    manifest = build_web_manifest()
    return JSONResponse(
        content=manifest.model_dump(mode="json"),
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@pwa_router.get("/sw.js", include_in_schema=False)
async def service_worker() -> Response:
    scope = join_url_path(core_settings.frontend_path, "")
    return Response(
        content=build_service_worker(),
        media_type="application/javascript; charset=utf-8",
        headers={
            "Cache-Control": "no-cache",
            "Service-Worker-Allowed": scope,
        },
    )


@pwa_router.get("/offline", include_in_schema=False)
async def offline(request: Request) -> Response:
    # Ensure the precached offline fallback never renders authenticated user PII.
    request.state.user = None
    return templates.TemplateResponse(request, "offline.html")


@router.get("/")
async def index() -> Response:
    return RedirectResponse(url="/login")


@router.get("/home")
async def home(request: Request) -> Response:
    return templates.TemplateResponse(request, "home.html", {"legal": runtime_settings.get_legal_context()})


@router.get("/assets/backgrounds/{slug}")
async def get_background_asset(
    slug: str,
    request: Request,
    settings_service: SystemSettingsDep,
) -> Response:
    if slug not in BACKGROUND_SLUGS:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    asset = await settings_service.get_background_asset(slug)
    return build_background_asset_response(request, asset)


@router.get("/register")
async def register(
    request: Request,
    providers_meta: ProvidersMetaDep,
    user: Annotated[User | None, Depends(get_user_or_none)],
) -> Response:
    if user:
        return RedirectResponse(url="/profile")
    policy = runtime_settings.get_auth_policy()
    return templates.TemplateResponse(
        request,
        "register.html",
        {"providers_meta": providers_meta, "registration_disabled": not policy.allow_registration},
    )


@router.get("/login")
async def login(
    request: Request,
    providers_meta: ProvidersMetaDep,
    user: Annotated[User | None, Depends(get_user_or_none)],
) -> Response:
    if user:
        return RedirectResponse(url="/profile")
    return templates.TemplateResponse(request, "authorize.html", {"providers_meta": providers_meta})


@router.get("/authorize")
async def authorize(  # noqa: PLR0913
    request: Request,
    providers_meta: ProvidersMetaDep,
    user: Annotated[User | None, Depends(get_user_or_none)],
    consent: Annotated[OAuth2ConsentRequest, Depends(valid_consent)],
    authorization_code_grant: Annotated[AuthorizationCodeGrant, Depends()],
    cache: CacheDep,
) -> Response:
    assert consent.client_id is not None
    assert consent.redirect_uri is not None
    app = await authorization_code_grant.validate_client(consent.client_id)
    if user is None:
        request.session["consent"] = consent.model_dump(mode="json")
        return templates.TemplateResponse(
            request,
            "authorize.html",
            {"app": app, "providers_meta": providers_meta},
            headers=consent_headers(consent.redirect_uri),
        )
    csrf_token = await create_consent_session(request, cache, user, consent)
    return templates.TemplateResponse(
        request,
        "consent.html",
        {
            "app": app,
            "user": user,
            "consent": consent,
            "redirect_host": urlsplit(consent.redirect_uri).netloc,
            "csrf_token": csrf_token,
        },
        headers=consent_headers(consent.redirect_uri),
    )


@router.post("/authorize")
async def submit_consent(  # noqa: PLR0913
    request: Request,
    user: Annotated[User, Depends(get_user)],
    authorization_code_grant: Annotated[AuthorizationCodeGrant, Depends()],
    cache: CacheDep,
    csrf_token: Annotated[str, Form()],
    decision: Annotated[str, Form()],
    scopes: Annotated[list[str] | None, Form()] = None,
) -> Response:
    consent, redirect_uri = await consume_consent_submission(
        request,
        cache,
        user,
        authorization_code_grant,
        csrf_token=csrf_token,
        decision=decision,
        scopes=scopes,
    )
    return RedirectResponse(redirect_uri, status_code=303, headers=consent_headers(consent.redirect_uri))


@router.get("/profile")
async def profile(request: Request, user: Annotated[User, Depends(get_user)]) -> Response:
    return templates.TemplateResponse(request, "profile.html", {"user": user})


@router.get("/settings")
async def account_settings(  # noqa: PLR0913 - FastAPI-injected request dependencies
    request: Request,
    providers_meta: ProvidersMetaDep,
    oauth_accounts: OAuthAccountsDep,
    totp: TOTPDep,
    passkeys: PasskeyDep,
    user: Annotated[User, Depends(get_user)],
) -> Response:
    page = await oauth_accounts.paginate(user)
    connected = {a.provider for a in page.items}
    totp_status = await totp.get_status(user.id)
    passkeys_count = await passkeys.count_for_user(user.id)
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "user": user,
            "connected_providers": connected,
            "providers_meta": providers_meta,
            "totp_status": totp_status,
            "passkeys_count": passkeys_count,
        },
    )


@router.get("/settings/two-factor")
async def two_factor_settings(
    request: Request,
    totp: TOTPDep,
    user: Annotated[User, Depends(get_user)],
) -> Response:
    totp_status = await totp.get_status(user.id)
    return templates.TemplateResponse(
        request,
        "two-factor.html",
        {
            "user": user,
            "totp_status": totp_status,
        },
    )


@router.get("/settings/passkeys")
async def passkeys_settings(
    request: Request,
    passkeys: PasskeyDep,
    user: Annotated[User, Depends(get_user)],
) -> Response:
    items = await passkeys.list_for_user(user.id)
    return templates.TemplateResponse(
        request,
        "passkeys.html",
        {
            "user": user,
            "passkeys": items,
        },
    )


@router.get("/restore")
async def restore_account(
    request: Request,
) -> Response:
    if not runtime_settings.get_auth_policy().allow_password_recovery:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse(request, "restore-account.html")


@router.get("/verify-action")
async def verify_action(
    request: Request,
    verified: Annotated[bool, Depends(is_action_verified)],
    action: UserAction,
) -> Response:
    if verified:
        return RedirectResponse(ACTION_REDIRECT_PATHS[action])
    return templates.TemplateResponse(request, "verify-action.html")


@router.get("/change-password")
async def change_password(
    request: Request,
    user: Annotated[User | None, Depends(get_user_or_none)],
    verified: Annotated[bool, Depends(is_action_verified)],
) -> Response:
    if not verified:
        return RedirectResponse(f"/verify-action?action={UserAction.change_password}")
    return templates.TemplateResponse(request, "change-password.html", {"user": user})


@router.get("/change-email")
async def change_email(
    request: Request,
    user: Annotated[User, Depends(get_user)],
    verified: Annotated[bool, Depends(is_action_verified)],
) -> Any:
    if not verified:
        return RedirectResponse(f"/verify-action?action={UserAction.change_email}")
    return templates.TemplateResponse(request, "change-email.html", {"user": user})


@router.get("/delete-account")
async def delete_account(
    request: Request,
    user: Annotated[User, Depends(get_user)],
    verified: Annotated[bool, Depends(is_action_verified)],
) -> Response:
    if not verified:
        return RedirectResponse(f"/verify-action?action={UserAction.delete_account}")
    return templates.TemplateResponse(request, "delete-account.html", {"user": user})


@router.get("/logout", status_code=status.HTTP_200_OK)
async def logout() -> Any:
    response = RedirectResponse(url="/login")
    cookie_transport.delete_token(response)
    return response


@router.get("/.well-known/openid-configuration")
async def openid_configuration(server_url: ServerURLDep) -> DiscoveryDocument:
    return get_discovery_document(server_url)


@router.get("/.well-known/jwks.json", name="openid_jwks")
async def get_jwks() -> JWKS:
    return jwks


@router.get("/terms")
async def terms(request: Request) -> Response:
    return templates.TemplateResponse(request, "terms.html", {"legal": runtime_settings.get_legal_context()})


@router.get("/privacy")
async def privacy(request: Request) -> Response:
    return templates.TemplateResponse(request, "privacy.html", {"legal": runtime_settings.get_legal_context()})
