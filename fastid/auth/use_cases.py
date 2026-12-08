from fastid.auth.exceptions import InvalidTokenError, UserAlreadyExistsError, UserIDNotFoundError
from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import UserCreate
from fastid.auth.server import ServerURLDep
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.base import UseCase
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.database.utils import UUIDv7
from fastid.notify.schemas import UserAction
from fastid.notify.utils import resolve_user_contact
from fastid.security.exceptions import JWTError
from fastid.security.jwt import jwt_backend
from fastid.settings.exceptions import AuthFeatureDisabledError
from fastid.settings.utils import runtime_settings, validate_password_policy


class AuthUseCases(UseCase):
    def __init__(self, uow: UOWDep, cache: CacheDep, server_url: ServerURLDep) -> None:
        self.uow = uow
        self.cache = cache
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
        audience = self.server_url if token_type == "verify" else None  # noqa: S105
        try:
            payload = jwt_backend.validate(token_type, token, issuer=self.server_url, audience=audience)
        except JWTError as e:
            raise InvalidTokenError from e
        if payload.oauth_client_id is not None and not allow_delegated:
            raise InvalidTokenError
        try:
            return await self.uow.users.get(UUIDv7(payload.sub))
        except NoResultFoundError as e:
            raise UserIDNotFoundError from e

    async def check_verify_token(self, token: str, *, allowed_actions: set[UserAction]) -> bool:
        try:
            payload = jwt_backend.validate("verify", token, issuer=self.server_url, audience=self.server_url)
        except JWTError:
            return False
        if not payload.jti or not payload.action or payload.action not in {str(a) for a in allowed_actions}:
            return False
        try:
            await self.cache.get(f"verify:jti:{payload.jti}")
        except KeyNotFoundError:
            return False
        return True

    async def consume_verify_token(
        self,
        token: str,
        *,
        allowed_actions: set[UserAction],
        expected_contact: str | None = None,
        allow_current_contact: bool = False,
    ) -> User:
        try:
            payload = jwt_backend.validate("verify", token, issuer=self.server_url, audience=self.server_url)
        except JWTError as e:
            raise InvalidTokenError from e
        if (
            not payload.jti
            or not payload.action
            or not payload.contact
            or payload.action not in {str(a) for a in allowed_actions}
        ):
            raise InvalidTokenError
        try:
            await self.cache.get(f"verify:jti:{payload.jti}")
        except KeyNotFoundError as e:
            raise InvalidTokenError from e
        try:
            user = await self.uow.users.get(UUIDv7(payload.sub))
        except NoResultFoundError as e:
            raise UserIDNotFoundError from e
        valid_contacts = (
            {resolve_user_contact(user)} if expected_contact is None else {expected_contact.strip().lower()}
        )
        if expected_contact is not None and allow_current_contact:
            valid_contacts.add(resolve_user_contact(user))
        if payload.contact not in valid_contacts:
            raise InvalidTokenError
        try:
            await self.cache.pop(f"verify:jti:{payload.jti}")
        except KeyNotFoundError as e:
            raise InvalidTokenError from e
        return user
