from typing import Any

from fastapi import APIRouter, BackgroundTasks, Response, status

from fastid.auth.dependencies import (
    AuthDep,
    UserChangePasswordVTDep,
    UserDeleteAccountVTDep,
    UserDep,
    VerifyTokenDep,
    vt_transport,
)
from fastid.auth.schemas import (
    UserChangeEmail,
    UserChangePassword,
    UserDTO,
    UserUpdate,
)
from fastid.notify.dependencies import NotifyDep
from fastid.notify.schemas import UserAction
from fastid.profile.avatars import router as avatar_router
from fastid.profile.dependencies import ProfilesDep
from fastid.webhooks.dependencies import WebhooksDep
from fastid.webhooks.models import WebhookType
from fastid.webhooks.schemas import SendWebhookRequest

router = APIRouter(tags=["Users"])
router.include_router(avatar_router)


@router.patch("/users/me/profile", response_model=UserDTO, status_code=status.HTTP_200_OK)
async def patch(
    service: ProfilesDep, user: UserDep, dto: UserUpdate, webhooks: WebhooksDep, background: BackgroundTasks
) -> Any:
    user = await service.update_profile(user, dto)
    webhook = SendWebhookRequest(
        type=WebhookType.user_update_profile, payload=UserDTO.model_validate(user).model_dump(mode="json")
    )
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return user


@router.patch(
    "/users/me/email",
    response_model=UserDTO,
    status_code=status.HTTP_200_OK,
)
async def change_email(  # noqa: PLR0913
    service: ProfilesDep,
    auth_service: AuthDep,
    notify_service: NotifyDep,
    verify_token: VerifyTokenDep,
    dto: UserChangeEmail,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
    response: Response,
) -> Any:
    user = await auth_service.consume_verify_token(
        verify_token,
        allowed_actions={UserAction.change_email},
        expected_contact=dto.new_email,
        allow_current_contact=True,
    )
    await notify_service.validate_otp(
        user,
        dto.code,
        expected_action=UserAction.change_email,
        expected_contact=dto.new_email,
    )
    user = await service.change_email(user, dto)
    vt_transport.delete_token(response)
    webhook = SendWebhookRequest(
        type=WebhookType.user_change_email, payload=UserDTO.model_validate(user).model_dump(mode="json")
    )
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return user


@router.patch(
    "/users/me/password",
    response_model=UserDTO,
    status_code=status.HTTP_200_OK,
)
async def change_password(  # noqa: PLR0913
    service: ProfilesDep,
    user: UserChangePasswordVTDep,
    dto: UserChangePassword,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
    response: Response,
) -> Any:
    user = await service.change_password(user, dto)
    vt_transport.delete_token(response)
    webhook = SendWebhookRequest(
        type=WebhookType.user_change_password, payload=UserDTO.model_validate(user).model_dump(mode="json")
    )
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return user


@router.delete(
    "/users/me",
    response_model=UserDTO,
    status_code=status.HTTP_200_OK,
)
async def delete(
    service: ProfilesDep,
    user: UserDeleteAccountVTDep,
    webhooks: WebhooksDep,
    background: BackgroundTasks,
    response: Response,
) -> Any:
    user = await service.delete_account(user)
    vt_transport.delete_token(response)
    webhook = SendWebhookRequest(
        type=WebhookType.user_delete, payload=UserDTO.model_validate(user).model_dump(mode="json")
    )
    background.add_task(webhooks.send, webhook)  # pragma: nocover
    return user
