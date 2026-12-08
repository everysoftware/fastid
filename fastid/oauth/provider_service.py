from __future__ import annotations

from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from fastid.database.uow import SQLAlchemyUOW

from fastid.database.exceptions import NoResultFoundError
from fastid.database.schemas import Sorting
from fastid.oauth.constants import DEFAULT_CUSTOM_BUTTON_COLOR, OAUTH_PROVIDER_NAMES
from fastid.oauth.exceptions import (
    OAuthProviderAlreadyExistsError,
    OAuthProviderNotFoundError,
    OAuthProviderValidationError,
)
from fastid.oauth.models import OAuthProvider
from fastid.oauth.repositories import OAuthProviderNameSpecification
from fastid.oauth.schemas import BuiltinOAuthProviderUpdate, CustomOAuthProviderPayload, OAuthProviderDTO
from fastid.oauth.utils import (
    normalize_scopes,
    validate_button_color,
    validate_provider_slug,
    validate_provider_url,
)


@dataclass(frozen=True, slots=True)
class _ValidatedCustomFields:
    display_name: str
    client_id: str
    issuer_url: str | None
    authorization_url: str | None
    token_url: str | None
    userinfo_url: str | None
    jwks_uri: str | None
    scopes: str
    icon_url: str | None
    button_color: str


def _to_dto(provider: OAuthProvider) -> OAuthProviderDTO:
    return OAuthProviderDTO(
        id=provider.id,
        created_at=provider.created_at,
        updated_at=provider.updated_at,
        name=provider.name,
        enabled=provider.enabled,
        client_id=provider.client_id,
        has_secret=bool(provider.client_secret),
        display_name=provider.display_name,
        is_custom=provider.is_custom,
        issuer_url=provider.issuer_url,
        authorization_url=provider.authorization_url,
        token_url=provider.token_url,
        userinfo_url=provider.userinfo_url,
        jwks_uri=provider.jwks_uri,
        scopes=provider.scopes,
        use_pkce=provider.use_pkce,
        icon_url=provider.icon_url,
        button_color=provider.button_color,
    )


class OAuthProviderService:
    def __init__(self, uow: SQLAlchemyUOW) -> None:
        self.uow = uow

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[SQLAlchemyUOW]:
        if self.uow.is_active:
            yield self.uow
        else:
            async with self.uow:
                yield self.uow

    async def list_providers(self) -> tuple[list[OAuthProviderDTO], list[OAuthProviderDTO]]:
        async with self._transaction() as uow:
            rows = await uow.oauth_providers.list_all(sorting=Sorting(field="created_at", order="asc"))
            by_name = {row.name: row for row in rows}
            builtins: list[OAuthProvider] = []
            created_missing = False
            for name in OAUTH_PROVIDER_NAMES:
                provider = by_name.get(name)
                if provider is None:
                    provider = OAuthProvider(name=name, enabled=False, client_id="", client_secret="", is_custom=False)
                    await uow.oauth_providers.add(provider)
                    created_missing = True
                builtins.append(provider)
            if created_missing:
                await uow.flush()
            builtin_dtos = [_to_dto(item) for item in builtins]
            custom_dtos = [
                _to_dto(item)
                for item in sorted(
                    (row for row in rows if row.is_custom),
                    key=lambda item: (item.display_name or item.name).lower(),
                )
            ]
            return builtin_dtos, custom_dtos

    async def get_by_name(self, name: str) -> OAuthProviderDTO:
        async with self._transaction() as uow:
            try:
                provider = await uow.oauth_providers.find(OAuthProviderNameSpecification(name))
            except NoResultFoundError as e:
                raise OAuthProviderNotFoundError from e
            return _to_dto(provider)

    async def update_builtin(self, name: str, data: BuiltinOAuthProviderUpdate) -> OAuthProviderDTO:
        if name not in OAUTH_PROVIDER_NAMES:
            raise OAuthProviderNotFoundError
        client_id = data.client_id.strip()
        if data.enabled and not client_id:
            msg = "Client ID is required when enabling a provider."
            raise OAuthProviderValidationError(msg)
        async with self._transaction() as uow:
            try:
                provider = await uow.oauth_providers.find(OAuthProviderNameSpecification(name))
            except NoResultFoundError as e:
                raise OAuthProviderNotFoundError from e
            provider.enabled = data.enabled
            provider.client_id = client_id
            if data.client_secret:
                provider.client_secret = data.client_secret
            await uow.flush()
            return _to_dto(provider)

    async def toggle_provider(self, name: str) -> OAuthProviderDTO:
        async with self._transaction() as uow:
            try:
                provider = await uow.oauth_providers.find(OAuthProviderNameSpecification(name))
            except NoResultFoundError as e:
                raise OAuthProviderNotFoundError from e
            next_enabled = not provider.enabled
            if next_enabled and not provider.client_id.strip():
                msg = "Configure Client ID before enabling this provider."
                raise OAuthProviderValidationError(msg)
            provider.enabled = next_enabled
            await uow.flush()
            return _to_dto(provider)

    async def create_custom(self, data: CustomOAuthProviderPayload) -> OAuthProviderDTO:
        slug = validate_provider_slug(data.name)
        validated = self._validate_custom_fields(data)
        async with self._transaction() as uow:
            if await uow.oauth_providers.exists(OAuthProviderNameSpecification(slug)):
                raise OAuthProviderAlreadyExistsError
            provider = OAuthProvider(
                name=slug,
                display_name=validated.display_name,
                is_custom=True,
                enabled=data.enabled,
                client_id=validated.client_id,
                client_secret=data.client_secret.strip(),
                issuer_url=validated.issuer_url,
                authorization_url=validated.authorization_url,
                token_url=validated.token_url,
                userinfo_url=validated.userinfo_url,
                jwks_uri=validated.jwks_uri,
                scopes=validated.scopes,
                use_pkce=data.use_pkce,
                icon_url=validated.icon_url,
                button_color=validated.button_color,
            )
            await uow.oauth_providers.add(provider)
            await uow.flush()
            return _to_dto(provider)

    async def update_custom(self, slug: str, data: CustomOAuthProviderPayload) -> OAuthProviderDTO:
        validated = self._validate_custom_fields(data)
        async with self._transaction() as uow:
            try:
                provider = await uow.oauth_providers.find(OAuthProviderNameSpecification(slug))
            except NoResultFoundError as e:
                raise OAuthProviderNotFoundError from e
            if not provider.is_custom:
                msg = "Built-in providers cannot be edited as custom providers."
                raise OAuthProviderValidationError(msg)
            provider.display_name = validated.display_name
            provider.enabled = data.enabled
            provider.client_id = validated.client_id
            if data.client_secret:
                provider.client_secret = data.client_secret.strip()
            provider.issuer_url = validated.issuer_url
            provider.authorization_url = validated.authorization_url
            provider.token_url = validated.token_url
            provider.userinfo_url = validated.userinfo_url
            provider.jwks_uri = validated.jwks_uri
            provider.scopes = validated.scopes
            provider.use_pkce = data.use_pkce
            provider.icon_url = validated.icon_url
            provider.button_color = validated.button_color
            await uow.flush()
            return _to_dto(provider)

    async def delete_custom(self, slug: str) -> None:
        async with self._transaction() as uow:
            try:
                provider = await uow.oauth_providers.find(OAuthProviderNameSpecification(slug))
            except NoResultFoundError as e:
                raise OAuthProviderNotFoundError from e
            if not provider.is_custom:
                msg = "Built-in providers cannot be deleted."
                raise OAuthProviderValidationError(msg)
            await uow.oauth_providers.delete(provider)
            await uow.flush()

    @staticmethod
    def _validate_custom_fields(data: CustomOAuthProviderPayload) -> _ValidatedCustomFields:
        display_name = data.display_name.strip()
        if not display_name:
            msg = "Display Name is required."
            raise OAuthProviderValidationError(msg)
        client_id = data.client_id.strip()
        if not client_id:
            msg = "Client ID is required."
            raise OAuthProviderValidationError(msg)
        issuer_url = validate_provider_url(data.issuer_url, field_label="Issuer URL")
        authorization_url = validate_provider_url(data.authorization_url, field_label="Authorization URL")
        token_url = validate_provider_url(data.token_url, field_label="Token URL")
        userinfo_url = validate_provider_url(data.userinfo_url, field_label="Userinfo URL")
        jwks_uri = validate_provider_url(data.jwks_uri, field_label="JWKS URI")

        if not issuer_url and (not authorization_url or not token_url):
            msg = "Provide either an Issuer URL (OIDC discovery) or both Authorization URL and Token URL."
            raise OAuthProviderValidationError(msg)
        if not issuer_url and not userinfo_url and not jwks_uri:
            msg = "Provide a Userinfo URL or JWKS URI when Issuer URL is not set."
            raise OAuthProviderValidationError(msg)

        icon_url = validate_provider_url(data.icon_url, field_label="Icon URL", allow_relative=True)
        button_color = validate_button_color(data.button_color) or DEFAULT_CUSTOM_BUTTON_COLOR
        scopes = normalize_scopes(data.scopes)

        return _ValidatedCustomFields(
            display_name=display_name,
            client_id=client_id,
            issuer_url=issuer_url,
            authorization_url=authorization_url,
            token_url=token_url,
            userinfo_url=userinfo_url,
            jwks_uri=jwks_uri,
            scopes=scopes,
            icon_url=icon_url,
            button_color=button_color,
        )
