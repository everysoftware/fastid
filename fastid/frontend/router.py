import json
import secrets
from typing import Annotated, Any
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import JSONResponse, RedirectResponse

from fastid.auth.dependencies import PasskeyDep, TOTPDep, cookie_transport
from fastid.auth.exceptions import InvalidConsentError
from fastid.auth.grants import AuthorizationCodeGrant
from fastid.auth.models import User
from fastid.auth.schemas import JWKS, DiscoveryDocument, OAuth2ConsentRequest
from fastid.auth.server import ServerURLDep
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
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
from fastid.notify.schemas import UserAction
from fastid.oauth.dependencies import OAuthAccountsDep
from fastid.oauth.metadata import ProvidersMetaDep
from fastid.settings.dependencies import SystemSettingsDep
from fastid.settings.utils import runtime_settings

router = APIRouter(dependencies=[Depends(get_user_or_none)])
pwa_router = APIRouter()


@pwa_router.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest() -> Response:
    manifest = build_web_manifest()
    return JSONResponse(
        content=manifest.model_dump(mode="json"),
        media_type="application/manifest+json",
        headers={"Cache-Control": "no-cache"},
    )


@pwa_router.get("/sw.js", include_in_schema=False)
def service_worker() -> Response:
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
def offline(request: Request) -> Response:
    # Ensure the precached offline fallback never renders authenticated user PII.
    request.state.user = None
    return templates.TemplateResponse(request, "offline.html")


@router.get("/")
def index() -> Response:
    return RedirectResponse(url="/login")


@router.get("/assets/backgrounds/{slug}")
async def get_background_asset(
    slug: str,
    request: Request,
    settings_service: SystemSettingsDep,
) -> Response:
    if slug not in {"auth_background", "account_background", "admin_background"}:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    asset = await settings_service.get_background_asset(slug)
    if asset is None:
        return Response(status_code=status.HTTP_404_NOT_FOUND)
    etag_header = f'"{asset.etag}"'
    if request.headers.get("if-none-match") == etag_header:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers={"ETag": etag_header})
    return Response(
        content=asset.data,
        media_type=asset.content_type,
        headers={
            "ETag": etag_header,
            "Cache-Control": "public, max-age=86400",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/register")
def register(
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
def login(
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
    if user is None:
        app = await authorization_code_grant.validate_client(consent.client_id)
        request.session["consent"] = consent.model_dump(mode="json")
        return templates.TemplateResponse(
            request,
            "authorize.html",
            {"app": app, "providers_meta": providers_meta},
            headers=consent_headers(consent.redirect_uri),
        )
    app = await authorization_code_grant.validate_client(consent.client_id)
    csrf_token = secrets.token_urlsafe(32)
    request.session["consent_csrf"] = csrf_token
    await cache.set(
        f"consent:{csrf_token}",
        json.dumps({"user_id": str(user.id), "request": consent.model_dump(mode="json")}),
        expire=600,
    )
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


CONSENT_HEADERS = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
}


def consent_headers(redirect_uri: str | None) -> dict[str, str]:
    headers = dict(CONSENT_HEADERS)
    if redirect_uri is None:
        return headers
    target = urlsplit(redirect_uri)
    if target.scheme:
        # Escape CSP separators; the callback itself was checked against the client's registry.
        destination = (
            f"{target.scheme}://{quote(target.netloc, safe=':[]-._')}" if target.netloc else f"{target.scheme}:"
        )
        headers["Content-Security-Policy"] = headers["Content-Security-Policy"].replace(
            "form-action 'self'", f"form-action 'self' {destination}"
        )
    return headers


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
    expected = request.session.get("consent_csrf")
    if not expected or not secrets.compare_digest(expected.encode(), csrf_token.encode()):
        raise InvalidConsentError
    try:
        data = json.loads(await cache.get(f"consent:{csrf_token}"))
    except KeyNotFoundError as e:
        raise InvalidConsentError from e
    if data["user_id"] != str(user.id) or decision not in {"approve", "deny"}:
        raise InvalidConsentError
    consent = await authorization_code_grant.validate_consent(OAuth2ConsentRequest.model_validate(data["request"]))
    selected = set(filter(None, scopes or []))
    if not selected <= set(consent.scopes):
        raise InvalidConsentError
    try:
        await cache.pop(f"consent:{csrf_token}")
    except KeyNotFoundError as e:
        raise InvalidConsentError from e
    request.session.pop("consent_csrf", None)
    request.session.pop("consent", None)
    assert consent.redirect_uri is not None
    if decision == "deny":
        parts = urlsplit(consent.redirect_uri)
        query = [*parse_qsl(parts.query, keep_blank_values=True), ("error", "access_denied")]
        if consent.state is not None:
            query.append(("state", consent.state))
        redirect_uri = urlunsplit(parts._replace(query=urlencode(query)))
    else:
        consent.scope = " ".join(scope for scope in consent.scopes if scope == "openid" or scope in selected)
        redirect_uri = await authorization_code_grant.approve_consent(consent, user)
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
def restore_account(
    request: Request,
) -> Response:
    if not runtime_settings.get_auth_policy().allow_password_recovery:
        return RedirectResponse(url="/login")
    return templates.TemplateResponse(
        request,
        "restore-account.html",
    )


ACTION_REDIRECT_PATHS: dict[UserAction, str] = {
    UserAction.change_email: "/change-email",
    UserAction.change_password: "/change-password",
    UserAction.delete_account: "/delete-account",
    UserAction.recover_password: "/recover-password",
}


@router.get("/verify-action")
def verify_action(
    request: Request,
    verified: Annotated[bool, Depends(is_action_verified)],
    action: UserAction,
) -> Response:
    if verified:
        return RedirectResponse(ACTION_REDIRECT_PATHS[action])
    return templates.TemplateResponse(
        request,
        "verify-action.html",
    )


@router.get("/change-password")
def change_password(
    request: Request,
    user: Annotated[User | None, Depends(get_user_or_none)],
    verified: Annotated[bool, Depends(is_action_verified)],
) -> Response:
    if not verified:
        return RedirectResponse(f"/verify-action?action={UserAction.change_password}")
    return templates.TemplateResponse(
        request,
        "change-password.html",
        {"user": user},
    )


@router.get("/change-email")
def change_email(
    request: Request,
    user: Annotated[User, Depends(get_user)],
    verified: Annotated[bool, Depends(is_action_verified)],
) -> Any:
    if not verified:
        return RedirectResponse(f"/verify-action?action={UserAction.change_email}")
    return templates.TemplateResponse(
        request,
        "change-email.html",
        {"user": user},
    )


@router.get("/delete-account")
def delete_account(
    request: Request,
    user: Annotated[User, Depends(get_user)],
    verified: Annotated[bool, Depends(is_action_verified)],
) -> Response:
    if not verified:
        return RedirectResponse(f"/verify-action?action={UserAction.delete_account}")
    return templates.TemplateResponse(
        request,
        "delete-account.html",
        {"user": user},
    )


@router.get(
    "/logout",
    status_code=status.HTTP_200_OK,
)
def logout() -> Any:
    response = RedirectResponse(url="/login")
    cookie_transport.delete_token(response)
    return response


@router.get("/.well-known/openid-configuration")
def openid_configuration(server_url: ServerURLDep) -> DiscoveryDocument:
    return get_discovery_document(server_url)


@router.get("/.well-known/jwks.json", name="openid_jwks")
def get_jwks() -> JWKS:
    return jwks


@router.get("/terms")
def terms(request: Request) -> Response:
    return templates.TemplateResponse(request, "terms.html", {"legal": runtime_settings.get_legal_context()})


@router.get("/privacy")
def privacy(request: Request) -> Response:
    return templates.TemplateResponse(request, "privacy.html", {"legal": runtime_settings.get_legal_context()})
