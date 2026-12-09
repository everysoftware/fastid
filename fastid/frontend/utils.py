from __future__ import annotations

import json
import secrets
from typing import TYPE_CHECKING, Final
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from fastapi import Request, Response, status

from fastid.auth.exceptions import InvalidConsentError
from fastid.auth.schemas import OAuth2ConsentRequest
from fastid.cache.exceptions import KeyNotFoundError
from fastid.notify.schemas import UserAction
from fastid.security.crypto import generate_secret_token

if TYPE_CHECKING:
    from fastid.auth.grants import AuthorizationCodeGrant
    from fastid.auth.models import User
    from fastid.cache.storage import CacheStorage
    from fastid.settings.schemas import BackgroundAssetDTO

BACKGROUND_SLUGS: Final[frozenset[str]] = frozenset({"auth_background", "account_background", "admin_background"})

CONSENT_HEADERS: Final[dict[str, str]] = {
    "Cache-Control": "no-store",
    "Pragma": "no-cache",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Content-Security-Policy": "frame-ancestors 'none'; form-action 'self'; base-uri 'none'",
}

ACTION_REDIRECT_PATHS: Final[dict[UserAction, str]] = {
    UserAction.change_email: "/change-email",
    UserAction.change_password: "/change-password",
    UserAction.delete_account: "/delete-account",
    UserAction.recover_password: "/recover-password",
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


def build_consent_denied_redirect(redirect_uri: str, state: str | None) -> str:
    parts = urlsplit(redirect_uri)
    query = [*parse_qsl(parts.query, keep_blank_values=True), ("error", "access_denied")]
    if state is not None:
        query.append(("state", state))
    return urlunsplit(parts._replace(query=urlencode(query)))


def build_background_asset_response(request: Request, asset: BackgroundAssetDTO | None) -> Response:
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


async def create_consent_session(
    request: Request,
    cache: CacheStorage,
    user: User,
    consent: OAuth2ConsentRequest,
) -> str:
    csrf_token = generate_secret_token(32)
    request.session["consent_csrf"] = csrf_token
    await cache.set(
        f"consent:{csrf_token}",
        json.dumps({"user_id": str(user.id), "request": consent.model_dump(mode="json")}),
        expire=600,
    )
    return csrf_token


async def consume_consent_submission(  # noqa: PLR0913
    request: Request,
    cache: CacheStorage,
    user: User,
    authorization_code_grant: AuthorizationCodeGrant,
    *,
    csrf_token: str,
    decision: str,
    scopes: list[str] | None,
) -> tuple[OAuth2ConsentRequest, str]:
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
        return consent, build_consent_denied_redirect(consent.redirect_uri, consent.state)
    consent.scope = " ".join(scope for scope in consent.scopes if scope == "openid" or scope in selected)
    return consent, await authorization_code_grant.approve_consent(consent, user)
