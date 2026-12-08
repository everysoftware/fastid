import contextlib

from fastid.auth.models import User
from fastid.auth.repositories import EmailUserSpecification
from fastid.auth.schemas import OAuth2Callback, TokenResponse
from fastid.auth.server import ServerURLDep
from fastid.core.base import UseCase
from fastid.database.dependencies import UOWDep
from fastid.database.exceptions import NoResultFoundError
from fastid.database.schemas import LimitOffset, Page, Sorting
from fastid.integrations.base.oauth import OAuth2Client
from fastid.integrations.dependencies import OAuth2RegistryDep
from fastid.integrations.exceptions import IntegrationError
from fastid.oauth.avatar_service import OAuthAvatarService
from fastid.oauth.exceptions import (
    OAuthAccountInUseError,
    OAuthAccountLinkingRequiredError,
    OAuthCallbackError,
)
from fastid.oauth.models import OAuthAccount
from fastid.oauth.repositories import (
    ProviderAccountSpecification,
    UserAccountPageSpecification,
    UserAccountSpecification,
)
from fastid.oauth.schemas import InspectProviderResponse, OpenIDBearer
from fastid.security.jwt import jwt_backend
from fastid.security.schemas import JWTPayload


class OAuthUseCases(UseCase):
    def __init__(
        self,
        uow: UOWDep,
        registry: OAuth2RegistryDep,
        server_url: ServerURLDep,
        avatar_service: OAuthAvatarService | None = None,
    ) -> None:
        self.uow = uow
        self.registry = registry
        self.server_url = server_url
        self.avatar_service = avatar_service or OAuthAvatarService()

    async def get_login_url(self, provider: str, state: str | None = None) -> str:
        async with self._get_client(provider) as client:
            if state is not None:
                return await client.login_url(state=state)
            return await client.login_url()

    async def inspect(self, provider: str) -> InspectProviderResponse:
        async with self._get_client(provider) as client:
            login_url = await client.login_url()
            return InspectProviderResponse(
                meta=client.meta,
                discovery=client.discovery,
                login_url=login_url,
            )

    async def login(self, provider: str, callback: OAuth2Callback) -> TokenResponse:
        open_id = await self._callback(provider, callback)
        try:
            account = await self.uow.oauth_accounts.find(ProviderAccountSpecification(open_id.provider, open_id.id))
        except NoResultFoundError:
            account = await self._register(open_id)
        user = await self.uow.users.get(account.user_id)
        await self._import_avatar_if_needed(user, open_id)
        await self.uow.commit()
        token_data = jwt_backend.create("access", JWTPayload(sub=str(user.id)), issuer=self.server_url)
        return TokenResponse(access_token=token_data[0])

    async def connect(
        self,
        user: User,
        provider: str,
        callback: OAuth2Callback,
    ) -> OAuthAccount:
        open_id = await self._callback(provider, callback)
        try:
            await self.uow.oauth_accounts.find(ProviderAccountSpecification(open_id.provider, open_id.id))
        except NoResultFoundError:
            pass
        else:
            raise OAuthAccountInUseError
        user.connect_open_id(open_id)
        account = OAuthAccount.from_open_id(open_id, user.id)
        account = await self.uow.oauth_accounts.add(account)
        await self._import_avatar_if_needed(user, open_id)
        await self.uow.commit()
        return account

    async def paginate(
        self,
        user: User,
    ) -> Page[OAuthAccount]:
        return await self.uow.oauth_accounts.get_many(
            UserAccountPageSpecification(user.id),
            pagination=LimitOffset(limit=10),
            sorting=Sorting(),
        )

    async def revoke(self, user: User, provider: str) -> OAuthAccount:
        account = await self.uow.oauth_accounts.find(UserAccountSpecification(user.id, provider))
        user.disconnect_open_id(account.provider)
        account = await self.uow.oauth_accounts.delete(account)
        await self.uow.commit()
        return account

    def _get_client(self, provider: str) -> OAuth2Client:
        return self.registry.get(provider)

    async def _callback(self, provider: str, callback: OAuth2Callback) -> OpenIDBearer:
        try:
            async with self._get_client(provider) as client:
                token = await client.login(callback)
                userinfo = await client.userinfo()
        except IntegrationError as e:
            raise OAuthCallbackError from e
        return OpenIDBearer(
            **userinfo.userinfo.model_dump(),
            **token.token.model_dump(),
            provider=provider,
        )

    async def _register(self, open_id: OpenIDBearer) -> OAuthAccount:
        user = None
        if open_id.email:
            with contextlib.suppress(NoResultFoundError):
                user = await self.uow.users.find(EmailUserSpecification(open_id.email))
        if user is None:
            user = User.from_open_id(open_id)
            user = await self.uow.users.add(user)
        else:
            if not user.is_verified or not open_id.email_verified:
                raise OAuthAccountLinkingRequiredError
            user.connect_open_id(open_id)
        account = OAuthAccount.from_open_id(open_id, user.id)
        await self.uow.oauth_accounts.add(account)
        return account

    async def _import_avatar_if_needed(self, user: User, open_id: OpenIDBearer) -> None:
        if user.has_avatar or not open_id.picture:
            return
        avatar_bytes = await self.avatar_service.import_from_url(open_id.picture)
        if avatar_bytes is not None:
            user.avatar_image = avatar_bytes
