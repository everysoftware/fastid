from fastid.auth.exceptions import InvalidTokenError, UserAlreadyExistsError, UserIDNotFoundError
from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import UserCreate
from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.base import UseCase
from fastid.core.dependencies import ServerURLDep
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.notify.schemas import UserAction
from fastid.notify.utils import resolve_valid_verify_contacts
from fastid.security.exceptions import JWTError
from fastid.security.jwt import jwt_backend
from fastid.security.schemas import JWTPayload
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
        if payload.sub is None:
            raise InvalidTokenError
        try:
            return await self.uow.users.get(payload.sub)
        except NoResultFoundError as e:
            raise UserIDNotFoundError from e

    async def check_verify_token(self, token: str, *, allowed_actions: set[UserAction]) -> bool:
        try:
            await self._validate_verify_token(token, allowed_actions, require_contact=False)
        except InvalidTokenError:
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
        payload = await self._validate_verify_token(token, allowed_actions, require_contact=True)
        user = await self._get_user_by_sub(payload.sub)
        valid_contacts = resolve_valid_verify_contacts(
            user,
            expected_contact=expected_contact,
            allow_current_contact=allow_current_contact,
        )
        if payload.contact not in valid_contacts:
            raise InvalidTokenError
        assert payload.jti is not None
        await self._pop_verify_jti(payload.jti)
        return user

    async def _validate_verify_token(
        self,
        token: str,
        allowed_actions: set[UserAction],
        *,
        require_contact: bool,
    ) -> JWTPayload:
        try:
            payload = jwt_backend.validate_verify_token(token, issuer=self.server_url, audience=self.server_url)
        except JWTError as e:
            raise InvalidTokenError from e
        if (
            not payload.jti
            or not payload.action
            or (require_contact and not payload.contact)
            or payload.action not in {str(a) for a in allowed_actions}
        ):
            raise InvalidTokenError
        try:
            await self.cache.get(f"verify:jti:{payload.jti}")
        except KeyNotFoundError as e:
            raise InvalidTokenError from e
        return payload

    async def _get_user_by_sub(self, sub: str | None) -> User:
        if sub is None:
            raise UserIDNotFoundError
        try:
            return await self.uow.users.get(sub)
        except NoResultFoundError as e:
            raise UserIDNotFoundError from e

    async def _pop_verify_jti(self, jti: str) -> None:
        try:
            await self.cache.pop(f"verify:jti:{jti}")
        except KeyNotFoundError as e:
            raise InvalidTokenError from e
