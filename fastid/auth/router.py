from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Form, Request, status
from starlette.responses import JSONResponse, Response

from fastid.auth.client_resolver import OAuthClientResolver
from fastid.auth.dependencies import (
    AuthDep,
    PasskeyDep,
    TOTPDep,
    UserDep,
    UserInfoDep,
    auth_bus,
    cookie_transport,
    vt_transport,
)
from fastid.auth.exceptions import NotSupportedGrantError
from fastid.auth.grants import ClientCredentialsGrant, PasswordGrant, resolve_grant
from fastid.auth.schemas import (
    MFALoginRequest,
    MFAPasskeyOptionsRequest,
    MFAPasskeyVerifyRequest,
    OAuth2ClientCredentialsRequest,
    OAuth2Grant,
    OAuth2PasswordRequest,
    OAuth2TokenRequest,
    PasskeyDTO,
    PasskeyLoginOptionsRequest,
    PasskeyLoginVerifyRequest,
    PasskeyOptionsResponse,
    PasskeyRegisterVerifyRequest,
    PasskeyRenameRequest,
    RecoveryCodesResponse,
    SubscriberType,
    TokenIntrospectResponse,
    TokenResponse,
    TOTPCodeRequest,
    TOTPConfirmResponse,
    TOTPSetupResponse,
    TOTPStatusResponse,
    UserCreate,
    UserDTO,
)
from fastid.auth.utils import (
    build_userinfo_response,
    require_auth_feature,
    schedule_login_webhook,
)
from fastid.cache.dependencies import CacheDep
from fastid.core.dependencies import ServerURLDep
from fastid.database.dependencies import UOWRawDep
from fastid.database.uow import SQLAlchemyUOW
from fastid.notify.dependencies import NotifyDep
from fastid.notify.schemas import PushNotificationRequest
from fastid.security.dependencies import RateLimiterDep
from fastid.security.exceptions import JWTError
from fastid.security.jwt import jwt_backend
from fastid.settings.utils import runtime_settings
from fastid.webhooks.dependencies import WebhooksDep
from fastid.webhooks.models import WebhookType
from fastid.webhooks.schemas import SendWebhookRequest
from fastid.webhooks.senders.dependencies import SenderDep
from fastid.webhooks.use_cases import WebhookUseCases

router = APIRouter(tags=["Auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserDTO)
async def register(  # noqa: PLR0913 - FastAPI-injected request dependencies
    request: Request,
    service: AuthDep,
    notify: NotifyDep,
    webhooks: WebhooksDep,
    rate_limiter: RateLimiterDep,
    dto: UserCreate,
    background: BackgroundTasks,
) -> Any:
    await rate_limiter.enforce(
        request,
        scope="auth:register",
        limit_setting="security.rate_limit_register_max",
        identifier=dto.email,
    )
    user = await service.register(dto)
    background.add_task(notify.push_optional, user, PushNotificationRequest(template="welcome"))  # pragma: nocover
    webhook = SendWebhookRequest(
        type=WebhookType.user_registration, payload=UserDTO.model_validate(user).model_dump(mode="json")
    )
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return user  # pragma: nocover


@router.post("/login", status_code=status.HTTP_200_OK, response_model=TokenResponse)
async def login(  # noqa: PLR0913 - FastAPI-injected request dependencies
    request: Request,
    form: Annotated[OAuth2PasswordRequest, Form()],
    password_grant: Annotated[PasswordGrant, Depends()],
    totp: TOTPDep,
    passkeys: PasskeyDep,
    webhooks: WebhooksDep,
    rate_limiter: RateLimiterDep,
    background: BackgroundTasks,
) -> Any:
    await rate_limiter.enforce(
        request,
        scope="auth:login",
        limit_setting="security.rate_limit_login_max",
        identifier=form.username,
    )
    policy = runtime_settings.get_auth_policy()
    if form.grant_type != OAuth2Grant.password:
        raise NotSupportedGrantError
    require_auth_feature(policy.allow_password_login, "Password sign-in is disabled")
    auth_data = await password_grant.authorize(OAuth2PasswordRequest.model_validate(form))
    assert auth_data.user is not None
    totp_status = await totp.get_status(auth_data.user.id)
    if policy.allow_totp and totp_status.enabled:
        methods = ["totp"]
        if policy.allow_passkeys and await passkeys.count_for_user(auth_data.user.id) > 0:
            methods.append("passkey")
        mfa_token = await totp.create_mfa_challenge(auth_data.user.id)
        return JSONResponse(
            content={"mfa_required": True, "mfa_token": mfa_token, "methods": methods},
            status_code=status.HTTP_200_OK,
        )
    schedule_login_webhook(background, webhooks, auth_data.user)
    return cookie_transport.get_login_response(auth_data.token)


@router.post("/login/passkey/options", status_code=status.HTTP_200_OK, response_model=PasskeyOptionsResponse)
async def login_passkey_options(
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
    dto: Annotated[PasskeyLoginOptionsRequest | None, Body()] = None,
) -> PasskeyOptionsResponse:
    require_auth_feature(runtime_settings.get_auth_policy().allow_passkeys, "Passkey sign-in is disabled")
    return await passkeys.begin_authentication(dto.email if dto is not None else None, server_url)


@router.post("/login/passkey/verify", status_code=status.HTTP_200_OK, response_model=TokenResponse)
async def login_passkey_verify(  # noqa: PLR0913 - FastAPI-injected request dependencies
    dto: PasskeyLoginVerifyRequest,
    password_grant: Annotated[PasswordGrant, Depends()],
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
) -> Any:
    require_auth_feature(runtime_settings.get_auth_policy().allow_passkeys, "Passkey sign-in is disabled")
    user = await passkeys.verify_authentication(dto, server_url)
    auth_data = password_grant.grant(user, scope="*")
    assert auth_data.user is not None
    schedule_login_webhook(background, webhooks, auth_data.user)
    return cookie_transport.get_login_response(auth_data.token)


@router.post("/login/mfa/passkey/options", status_code=status.HTTP_200_OK, response_model=PasskeyOptionsResponse)
async def login_mfa_passkey_options(
    dto: MFAPasskeyOptionsRequest,
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
) -> PasskeyOptionsResponse:
    return await passkeys.begin_mfa_authentication(dto.mfa_token, server_url)


@router.post("/login/mfa/passkey/verify", status_code=status.HTTP_200_OK, response_model=TokenResponse)
async def login_mfa_passkey_verify(  # noqa: PLR0913 - FastAPI-injected request dependencies
    dto: MFAPasskeyVerifyRequest,
    password_grant: Annotated[PasswordGrant, Depends()],
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
) -> Any:
    user = await passkeys.verify_mfa_authentication(dto, server_url)
    auth_data = password_grant.grant(user, scope="*")
    assert auth_data.user is not None
    schedule_login_webhook(background, webhooks, auth_data.user)
    return cookie_transport.get_login_response(auth_data.token)


@router.post("/login/mfa", status_code=status.HTTP_200_OK, response_model=TokenResponse)
async def login_mfa(  # noqa: PLR0913 - FastAPI-injected request dependencies
    request: Request,
    dto: MFALoginRequest,
    password_grant: Annotated[PasswordGrant, Depends()],
    totp: TOTPDep,
    webhooks: WebhooksDep,
    rate_limiter: RateLimiterDep,
    background: BackgroundTasks,
) -> Any:
    await rate_limiter.enforce(request, scope="auth:mfa", limit_setting="security.rate_limit_login_max")
    user = await totp.verify_mfa_challenge(dto.mfa_token, dto.code)
    auth_data = password_grant.grant(user, scope="*")
    assert auth_data.user is not None
    schedule_login_webhook(background, webhooks, auth_data.user)
    return cookie_transport.get_login_response(auth_data.token)


@router.get("/mfa/totp/status", response_model=TOTPStatusResponse, status_code=status.HTTP_200_OK)
async def get_totp_status(user: UserDep, totp: TOTPDep) -> TOTPStatusResponse:
    return await totp.get_status(user.id)


@router.post("/mfa/totp/setup", response_model=TOTPSetupResponse, status_code=status.HTTP_200_OK)
async def setup_totp(user: UserDep, totp: TOTPDep) -> TOTPSetupResponse:
    require_auth_feature(runtime_settings.get_auth_policy().allow_totp, "Two-factor authentication is disabled")
    return await totp.begin_setup(user)


@router.post("/mfa/totp/confirm", response_model=TOTPConfirmResponse, status_code=status.HTTP_200_OK)
async def confirm_totp(dto: TOTPCodeRequest, user: UserDep, totp: TOTPDep) -> TOTPConfirmResponse:
    require_auth_feature(runtime_settings.get_auth_policy().allow_totp, "Two-factor authentication is disabled")
    return await totp.confirm_setup(user, dto.code)


@router.post(
    "/mfa/totp/recovery-codes/regenerate", response_model=RecoveryCodesResponse, status_code=status.HTTP_200_OK
)
async def regenerate_totp_recovery_codes(dto: TOTPCodeRequest, user: UserDep, totp: TOTPDep) -> RecoveryCodesResponse:
    return await totp.regenerate_recovery_codes(user, dto.code)


@router.post("/mfa/totp/disable", status_code=status.HTTP_204_NO_CONTENT)
async def disable_totp(dto: TOTPCodeRequest, user: UserDep, totp: TOTPDep) -> Response:
    await totp.disable(user, dto.code)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/mfa/passkeys", response_model=list[PasskeyDTO], status_code=status.HTTP_200_OK)
async def list_passkeys(user: UserDep, passkeys: PasskeyDep) -> list[PasskeyDTO]:
    return await passkeys.list_for_user(user.id)


@router.post("/mfa/passkeys/register/options", response_model=PasskeyOptionsResponse, status_code=status.HTTP_200_OK)
async def passkey_register_options(
    user: UserDep,
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
) -> PasskeyOptionsResponse:
    require_auth_feature(runtime_settings.get_auth_policy().allow_passkeys, "Passkeys are disabled")
    return await passkeys.begin_registration(user, server_url)


@router.post("/mfa/passkeys/register/verify", response_model=PasskeyDTO, status_code=status.HTTP_201_CREATED)
async def passkey_register_verify(
    request: Request,
    dto: PasskeyRegisterVerifyRequest,
    user: UserDep,
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
) -> PasskeyDTO:
    require_auth_feature(runtime_settings.get_auth_policy().allow_passkeys, "Passkeys are disabled")
    return await passkeys.verify_registration(user, dto, server_url, user_agent=request.headers.get("user-agent"))


@router.patch("/mfa/passkeys/{passkey_id}", response_model=PasskeyDTO, status_code=status.HTTP_200_OK)
async def rename_passkey(
    passkey_id: UUID,
    dto: PasskeyRenameRequest,
    user: UserDep,
    passkeys: PasskeyDep,
) -> PasskeyDTO:
    return await passkeys.rename(user.id, passkey_id, dto.name)


@router.delete("/mfa/passkeys/{passkey_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_passkey(
    passkey_id: UUID,
    user: UserDep,
    passkeys: PasskeyDep,
) -> Response:
    await passkeys.delete(user.id, passkey_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/token", status_code=status.HTTP_200_OK, response_model=TokenResponse)
async def authorize(  # noqa: PLR0913 - FastAPI-injected request dependencies
    request: Request,
    form: Annotated[OAuth2TokenRequest, Form()],
    uow: UOWRawDep,
    cache: CacheDep,
    server_url: ServerURLDep,
    sender: SenderDep,
    rate_limiter: RateLimiterDep,
    background: BackgroundTasks,
) -> Any:
    await rate_limiter.enforce(request, scope="auth:token", limit_setting="security.rate_limit_token_max")
    grant, request_cls = resolve_grant(form.grant_type, uow, cache, server_url)
    if isinstance(grant, ClientCredentialsGrant):
        return await grant.authorize_token(OAuth2ClientCredentialsRequest.model_validate(form))

    async with uow:
        auth_data = await grant.authorize(request_cls.model_validate(form))
    if auth_data.sub_type == SubscriberType.user and auth_data.user is not None:
        webhooks = WebhookUseCases(SQLAlchemyUOW(grant.uow.session_factory), grant.cache, sender)
        schedule_login_webhook(background, webhooks, auth_data.user)
    return auth_data.token


@router.post("/introspect", response_model=TokenIntrospectResponse, status_code=status.HTTP_200_OK)
async def introspect_token(  # noqa: PLR0913 - FastAPI-injected request dependencies
    token: Annotated[str, Form()],
    client_id: Annotated[str, Form()],
    client_secret: Annotated[str, Form()],
    uow: UOWRawDep,
    cache: CacheDep,
    server_url: ServerURLDep,
) -> TokenIntrospectResponse:
    resolver = OAuthClientResolver(uow, cache)
    await resolver.authenticate_client(client_id, client_secret)
    try:
        payload = jwt_backend.validate_access_token(token, issuer=server_url)
    except JWTError:
        return TokenIntrospectResponse(active=False)
    return TokenIntrospectResponse(
        active=True,
        sub=payload.sub,
        scope=payload.scope,
        client_id=payload.oauth_client_id,
        iss=payload.iss,
        iat=int(payload.iat.timestamp()) if payload.iat is not None else None,
        exp=int(payload.exp.timestamp()) if payload.exp is not None else None,
        roles=list(payload.roles or []),
        permissions=list(payload.permissions or []),
    )


@router.get("/userinfo", response_model=UserDTO, status_code=status.HTTP_200_OK)
async def me(user: UserInfoDep, token: Annotated[str, Depends(auth_bus)], server_url: ServerURLDep) -> Any:
    payload = jwt_backend.validate_access_token(token, issuer=server_url)
    return build_userinfo_response(user, payload)


@router.get("/logout", status_code=status.HTTP_200_OK)
async def logout() -> Any:
    response = Response()
    response = cookie_transport.delete_token(response)
    return vt_transport.delete_token(response)
