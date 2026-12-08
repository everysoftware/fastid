from typing import Annotated

from fastapi import Depends
from starlette.requests import Request

from fastid.api.exceptions import ClientError, UnauthorizedError
from fastid.auth.dependencies import AuthDep, cookie_transport, vt_transport
from fastid.auth.grants import AuthorizationCodeGrant
from fastid.auth.models import User
from fastid.auth.schemas import OAuth2ConsentRequest
from fastid.notify.schemas import UserAction

_ROUTE_ALLOWED_ACTIONS: dict[str, set[UserAction]] = {
    "/change-password": {UserAction.change_password, UserAction.recover_password},
    "/change-email": {UserAction.change_email},
    "/delete-account": {UserAction.delete_account},
    "/recover-password": {UserAction.recover_password},
}


async def get_user_or_none(
    auth: AuthDep,
    request: Request,
) -> User | None:
    request.state.user = None
    token = cookie_transport.get_token(request)
    if token is None:
        return None
    try:
        user = await auth.get_userinfo(token)
    except ClientError:
        return None
    else:
        request.state.user = user
        return user


async def get_user(
    auth: AuthDep,
    request: Request,
) -> User:
    token = cookie_transport.get_token(request)
    if token is None:
        raise UnauthorizedError
    try:
        return await auth.get_userinfo(token)
    except ClientError as e:
        raise UnauthorizedError from e


async def is_action_verified(
    request: Request,
    auth: AuthDep,
    action: UserAction | None = None,
) -> bool:
    token = vt_transport.get_token(request)
    if token is None:
        return False
    if action == UserAction.change_password:
        allowed = {UserAction.change_password, UserAction.recover_password}
    elif action is not None:
        allowed = {action}
    else:
        allowed = next(
            (actions for suffix, actions in _ROUTE_ALLOWED_ACTIONS.items() if request.url.path.endswith(suffix)),
            set(UserAction),
        )
    return await auth.check_verify_token(token, allowed_actions=allowed)


async def valid_consent(
    request: Request,
    consent: Annotated[OAuth2ConsentRequest, Depends()],
    authorization_code_grant: Annotated[AuthorizationCodeGrant, Depends()],
) -> OAuth2ConsentRequest:
    if not request.query_params:
        consent_data = request.session.get("consent")
        if consent_data is None:
            raise UnauthorizedError
        consent = OAuth2ConsentRequest.model_validate(consent_data)
    return await authorization_code_grant.validate_consent(consent)
