from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from starlette.responses import JSONResponse

from fastid.auth.dependencies import UserDep, UserOrNoneDep, vt_transport
from fastid.notify.dependencies import NotifyDep
from fastid.notify.exceptions import MethodDisabledError
from fastid.notify.schemas import PushNotificationRequest, SendOTPRequest, VerifyOTPRequest
from fastid.security.dependencies import RateLimiterDep
from fastid.settings.utils import runtime_settings

router = APIRouter(tags=["Notifications"])


@router.post("/email/send")
async def send_email(
    user: UserDep,
    notify_service: NotifyDep,
    dto: PushNotificationRequest,
    background: BackgroundTasks,
) -> None:
    if not runtime_settings.is_smtp_enabled():
        raise MethodDisabledError
    background.add_task(notify_service.push_email, user, dto)


@router.post("/telegram/send")
async def send_telegram(
    user: UserDep,
    notify_service: NotifyDep,
    dto: PushNotificationRequest,
    background: BackgroundTasks,
) -> None:
    background.add_task(notify_service.push_telegram, user, dto)


@router.post("/otp/send", tags=["OTP"])
async def send_otp(  # noqa: PLR0913 - FastAPI-injected request dependencies
    request: Request,
    user: UserOrNoneDep,
    notify_service: NotifyDep,
    rate_limiter: RateLimiterDep,
    dto: Annotated[SendOTPRequest, Depends()],
    background: BackgroundTasks,
) -> None:
    identifier = dto.email or (str(user.id) if user is not None else None)
    await rate_limiter.enforce(
        request,
        scope="notify:otp:send",
        limit_setting="security.rate_limit_otp_max",
        identifier=identifier,
    )
    notify_service.ensure_otp_available(user, dto)
    background.add_task(notify_service.push_otp, user, dto)


@router.post("/otp/verify", tags=["OTP"])
async def verify_otp(
    request: Request,
    user: UserOrNoneDep,
    notify_service: NotifyDep,
    rate_limiter: RateLimiterDep,
    dto: VerifyOTPRequest,
) -> JSONResponse:
    identifier = dto.email or (str(user.id) if user is not None else None)
    await rate_limiter.enforce(
        request,
        scope="notify:otp:verify",
        limit_setting="security.rate_limit_otp_max",
        identifier=identifier,
    )
    token = await notify_service.verify_otp(user, dto)
    response = JSONResponse(content={"verify_token": token})
    vt_transport.set_token(response, token)
    return response
