from typing import Annotated

from fastapi import Depends
from starlette.requests import Request

from fastid.api.exceptions import ClientError, UnauthorizedError
from fastid.auth.dependencies import AuthDep, cookie_transport, vt_transport
from fastid.auth.grants import AuthorizationCodeGrant
from fastid.auth.models import User
from fastid.auth.schemas import OAuth2ConsentRequest
from fastid.auth.server import ServerURLDep
from fastid.security.exceptions import JWTError
from fastid.security.jwt import (
    jwt_backend,
)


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


def is_action_verified(
    request: Request,
    server_url: ServerURLDep,
) -> bool:
    token = vt_transport.get_token(request)
    if token is None:
        return False
    try:
        jwt_backend.validate("verify", token, issuer=server_url)
    except JWTError:
        return False
    return True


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
