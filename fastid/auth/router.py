from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Body, Depends, Form, Request, status
from starlette.responses import JSONResponse, Response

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
from fastid.auth.grants import (
    AuthorizationCodeGrant,
    ClientCredentialsGrant,
    Grant,
    PasswordGrant,
    RefreshTokenGrant,
)
from fastid.auth.schemas import (
    MFALoginRequest,
    MFAPasskeyOptionsRequest,
    MFAPasskeyVerifyRequest,
    OAuth2AuthorizationCodeRequest,
    OAuth2ClientCredentialsRequest,
    OAuth2Grant,
    OAuth2PasswordRequest,
    OAuth2RefreshTokenRequest,
    OAuth2TokenRequest,
    PasskeyDTO,
    PasskeyLoginOptionsRequest,
    PasskeyLoginVerifyRequest,
    PasskeyOptionsResponse,
    PasskeyRegisterVerifyRequest,
    PasskeyRenameRequest,
    RecoveryCodesResponse,
    SubscriberType,
    TokenResponse,
    TOTPCodeRequest,
    TOTPConfirmResponse,
    TOTPSetupResponse,
    TOTPStatusResponse,
    UserCreate,
    UserDTO,
)
from fastid.auth.server import ServerURLDep
from fastid.cache.dependencies import CacheDep
from fastid.database.dependencies import UOWRawDep
from fastid.database.uow import SQLAlchemyUOW
from fastid.notify.dependencies import NotifyDep
from fastid.notify.schemas import PushNotificationRequest
from fastid.security.jwt import jwt_backend
from fastid.settings.exceptions import AuthFeatureDisabledError
from fastid.settings.utils import runtime_settings
from fastid.webhooks.dependencies import WebhooksDep
from fastid.webhooks.models import WebhookType
from fastid.webhooks.schemas import SendWebhookRequest
from fastid.webhooks.senders.dependencies import SenderDep
from fastid.webhooks.use_cases import WebhookUseCases

router = APIRouter(tags=["Auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserDTO)
async def register(
    service: AuthDep,
    notify: NotifyDep,
    webhooks: WebhooksDep,
    dto: UserCreate,
    background: BackgroundTasks,
) -> Any:
    user = await service.register(dto)
    notification = PushNotificationRequest(template="welcome")
    background.add_task(notify.push_optional, user, notification)  # pragma: nocover
    webhook = SendWebhookRequest(
        type=WebhookType.user_registration, payload=UserDTO.model_validate(user).model_dump(mode="json")
    )
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return user  # pragma: nocover


@router.post(
    "/login",
    status_code=status.HTTP_200_OK,
    response_model=TokenResponse,
)
async def login(  # noqa: PLR0913 - FastAPI-injected request dependencies
    form: Annotated[OAuth2PasswordRequest, Form()],
    password_grant: Annotated[PasswordGrant, Depends()],
    totp: TOTPDep,
    passkeys: PasskeyDep,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
) -> Any:
    policy = runtime_settings.get_auth_policy()
    match form.grant_type:
        case OAuth2Grant.password:
            if not policy.allow_password_login:
                msg = "Password sign-in is disabled"
                raise AuthFeatureDisabledError(msg)
            auth_data = await password_grant.authorize(OAuth2PasswordRequest.model_validate(form))
        case _:
            raise NotSupportedGrantError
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
    webhook = SendWebhookRequest(type=WebhookType.user_login, payload={"user": auth_data.user.model_dump(mode="json")})
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return cookie_transport.get_login_response(auth_data.token)


@router.post(
    "/login/passkey/options",
    status_code=status.HTTP_200_OK,
    response_model=PasskeyOptionsResponse,
)
async def login_passkey_options(
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
    dto: Annotated[PasskeyLoginOptionsRequest | None, Body()] = None,
) -> PasskeyOptionsResponse:
    if not runtime_settings.get_auth_policy().allow_passkeys:
        msg = "Passkey sign-in is disabled"
        raise AuthFeatureDisabledError(msg)
    email = dto.email if dto is not None else None
    return await passkeys.begin_authentication(email, server_url)


@router.post(
    "/login/passkey/verify",
    status_code=status.HTTP_200_OK,
    response_model=TokenResponse,
)
async def login_passkey_verify(  # noqa: PLR0913 - FastAPI-injected request dependencies
    dto: PasskeyLoginVerifyRequest,
    password_grant: Annotated[PasswordGrant, Depends()],
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
) -> Any:
    if not runtime_settings.get_auth_policy().allow_passkeys:
        msg = "Passkey sign-in is disabled"
        raise AuthFeatureDisabledError(msg)
    user = await passkeys.verify_authentication(dto, server_url)
    auth_data = password_grant.grant(user, scope="*")
    assert auth_data.user is not None
    webhook = SendWebhookRequest(type=WebhookType.user_login, payload={"user": auth_data.user.model_dump(mode="json")})
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return cookie_transport.get_login_response(auth_data.token)


@router.post(
    "/login/mfa/passkey/options",
    status_code=status.HTTP_200_OK,
    response_model=PasskeyOptionsResponse,
)
async def login_mfa_passkey_options(
    dto: MFAPasskeyOptionsRequest,
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
) -> PasskeyOptionsResponse:
    return await passkeys.begin_mfa_authentication(dto.mfa_token, server_url)


@router.post(
    "/login/mfa/passkey/verify",
    status_code=status.HTTP_200_OK,
    response_model=TokenResponse,
)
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
    webhook = SendWebhookRequest(type=WebhookType.user_login, payload={"user": auth_data.user.model_dump(mode="json")})
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return cookie_transport.get_login_response(auth_data.token)


@router.post(
    "/login/mfa",
    status_code=status.HTTP_200_OK,
    response_model=TokenResponse,
)
async def login_mfa(
    dto: MFALoginRequest,
    password_grant: Annotated[PasswordGrant, Depends()],
    totp: TOTPDep,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
) -> Any:
    user = await totp.verify_mfa_challenge(dto.mfa_token, dto.code)
    auth_data = password_grant.grant(user, scope="*")
    assert auth_data.user is not None
    webhook = SendWebhookRequest(type=WebhookType.user_login, payload={"user": auth_data.user.model_dump(mode="json")})
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return cookie_transport.get_login_response(auth_data.token)


@router.get("/mfa/totp/status", response_model=TOTPStatusResponse, status_code=status.HTTP_200_OK)
async def get_totp_status(user: UserDep, totp: TOTPDep) -> TOTPStatusResponse:
    return await totp.get_status(user.id)


@router.post("/mfa/totp/setup", response_model=TOTPSetupResponse, status_code=status.HTTP_200_OK)
async def setup_totp(user: UserDep, totp: TOTPDep) -> TOTPSetupResponse:
    if not runtime_settings.get_auth_policy().allow_totp:
        msg = "Two-factor authentication is disabled"
        raise AuthFeatureDisabledError(msg)
    return await totp.begin_setup(user)


@router.post("/mfa/totp/confirm", response_model=TOTPConfirmResponse, status_code=status.HTTP_200_OK)
async def confirm_totp(dto: TOTPCodeRequest, user: UserDep, totp: TOTPDep) -> TOTPConfirmResponse:
    if not runtime_settings.get_auth_policy().allow_totp:
        msg = "Two-factor authentication is disabled"
        raise AuthFeatureDisabledError(msg)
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
    if not runtime_settings.get_auth_policy().allow_passkeys:
        msg = "Passkeys are disabled"
        raise AuthFeatureDisabledError(msg)
    return await passkeys.begin_registration(user, server_url)


@router.post("/mfa/passkeys/register/verify", response_model=PasskeyDTO, status_code=status.HTTP_201_CREATED)
async def passkey_register_verify(
    request: Request,
    dto: PasskeyRegisterVerifyRequest,
    user: UserDep,
    passkeys: PasskeyDep,
    server_url: ServerURLDep,
) -> PasskeyDTO:
    if not runtime_settings.get_auth_policy().allow_passkeys:
        msg = "Passkeys are disabled"
        raise AuthFeatureDisabledError(msg)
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


@router.post(
    "/token",
    status_code=status.HTTP_200_OK,
    response_model=TokenResponse,
)
async def authorize(  # noqa: PLR0913 - FastAPI-injected request dependencies
    form: Annotated[OAuth2TokenRequest, Form()],
    uow: UOWRawDep,
    cache: CacheDep,
    server_url: ServerURLDep,
    sender: SenderDep,
    background: BackgroundTasks,
) -> Any:
    grant_types: dict[
        OAuth2Grant,
        type[PasswordGrant | AuthorizationCodeGrant | RefreshTokenGrant | ClientCredentialsGrant],
    ] = {
        OAuth2Grant.password: PasswordGrant,
        OAuth2Grant.authorization_code: AuthorizationCodeGrant,
        OAuth2Grant.refresh_token: RefreshTokenGrant,
        OAuth2Grant.client_credentials: ClientCredentialsGrant,
    }
    grant_type = grant_types.get(form.grant_type)
    if grant_type is None:
        raise NotSupportedGrantError
    grant: Grant = grant_type(uow, cache, server_url)

    if form.grant_type == OAuth2Grant.client_credentials:
        assert isinstance(grant, ClientCredentialsGrant)
        return await grant.authorize_token(OAuth2ClientCredentialsRequest.model_validate(form))

    async with uow:
        match form.grant_type:
            case OAuth2Grant.password:
                auth_data = await grant.authorize(OAuth2PasswordRequest.model_validate(form))
            case OAuth2Grant.authorization_code:
                auth_data = await grant.authorize(OAuth2AuthorizationCodeRequest.model_validate(form))
            case OAuth2Grant.refresh_token:
                auth_data = await grant.authorize(OAuth2RefreshTokenRequest.model_validate(form))
            case _:
                raise NotSupportedGrantError
    if auth_data.sub_type == SubscriberType.user and auth_data.user is not None:
        webhook = SendWebhookRequest(
            type=WebhookType.user_login, payload={"user": auth_data.user.model_dump(mode="json")}
        )
        webhooks = WebhookUseCases(SQLAlchemyUOW(grant.uow.session_factory), grant.cache, sender)
        background.add_task(webhooks.send, webhook)  # pragma: nocover
    return auth_data.token


@router.get("/userinfo", response_model=UserDTO, status_code=status.HTTP_200_OK)
def me(user: UserInfoDep, token: Annotated[str, Depends(auth_bus)], server_url: ServerURLDep) -> Any:
    payload = jwt_backend.validate_access_token(token, issuer=server_url)
    if payload.oauth_client_id is None:
        return user
    fields = {"id"}
    if "name" in payload.scopes:
        fields.update({"first_name", "last_name"})
    if "email" in payload.scopes:
        fields.update({"email", "is_verified"})
    return JSONResponse({"sub": str(user.id), **UserDTO.model_validate(user).model_dump(mode="json", include=fields)})


@router.get(
    "/logout",
    status_code=status.HTTP_200_OK,
)
def logout() -> Any:
    response = Response()
    response = cookie_transport.delete_token(response)
    return vt_transport.delete_token(response)
