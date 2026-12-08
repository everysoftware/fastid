from fastid.auth.exceptions import InvalidTokenError, UserAlreadyExistsError, UserIDNotFoundError
from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import UserCreate
from fastid.auth.server import ServerURLDep
from fastid.core.base import UseCase
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.database.utils import UUIDv7
from fastid.security.exceptions import JWTError
from fastid.security.jwt import jwt_backend
from fastid.settings.exceptions import AuthFeatureDisabledError
from fastid.settings.utils import runtime_settings, validate_password_policy


class AuthUseCases(UseCase):
    def __init__(self, uow: UOWDep, server_url: ServerURLDep) -> None:
        self.uow = uow
        self.server_url = server_url

    async def register(self, dto: UserCreate) -> User:
        policy = runtime_settings.get_auth_policy()
        if not policy.allow_registration:
            msg = "User registration is disabled"
            raise AuthFeatureDisabledError(msg)
        validate_password_policy(dto.password, policy)
        try:
            await self.uow.users.find(EmailUserSpecification(dto.email))
        except NoResultFoundError:
            pass
        else:
            raise UserAlreadyExistsError
        user = User.from_create(dto)
        user = await self.uow.users.add(user)
        await self.uow.commit()
        return user

    async def get_userinfo(self, token: str, *, token_type: str = "access", allow_delegated: bool = False) -> User:  # noqa: S107
        try:
            payload = jwt_backend.validate(token_type, token, issuer=self.server_url)
        except JWTError as e:
            raise InvalidTokenError from e
        if payload.oauth_client_id is not None and not allow_delegated:
            raise InvalidTokenError
        try:
            return await self.uow.users.get(UUIDv7(payload.sub))
        except NoResultFoundError as e:
            raise UserIDNotFoundError from e
