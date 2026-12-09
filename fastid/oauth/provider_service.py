from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from fastid.database.uow import SQLAlchemyUOW
    from fastid.oauth.schemas import (
        BuiltinOAuthProviderUpdate,
        CustomOAuthProviderPayload,
        OAuthProviderDTO,
        ValidatedCustomProviderFields,
    )

from fastid.database.exceptions import NoResultFoundError
from fastid.database.schemas import Sorting
from fastid.oauth.constants import BUILTIN_PROVIDER_PRESETS, OAUTH_PROVIDER_NAMES
from fastid.oauth.exceptions import (
    OAuthProviderAlreadyExistsError,
    OAuthProviderNotFoundError,
    OAuthProviderValidationError,
)
from fastid.oauth.models import OAuthProvider
from fastid.oauth.repositories import OAuthProviderNameSpecification
from fastid.oauth.utils import (
    provider_to_dto,
    validate_custom_provider_fields,
    validate_provider_slug,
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
            builtins = await self._ensure_builtin_providers(uow, rows)
            builtin_dtos = [provider_to_dto(item) for item in builtins]
            custom_dtos = [
                provider_to_dto(item)
                for item in sorted(
                    (row for row in rows if row.is_custom),
                    key=lambda item: (item.display_name or item.name).lower(),
                )
            ]
            return builtin_dtos, custom_dtos

    async def get_by_name(self, name: str) -> OAuthProviderDTO:
        async with self._transaction() as uow:
            provider = await self._find_provider(uow, name)
            return provider_to_dto(provider)

    async def update_builtin(self, name: str, data: BuiltinOAuthProviderUpdate) -> OAuthProviderDTO:
        if name not in OAUTH_PROVIDER_NAMES:
            raise OAuthProviderNotFoundError
        client_id = data.client_id.strip()
        if data.enabled and not client_id:
            msg = "Client ID is required when enabling a provider."
            raise OAuthProviderValidationError(msg)
        async with self._transaction() as uow:
            provider = await self._find_provider(uow, name)
            provider.enabled = data.enabled
            provider.client_id = client_id
            if data.client_secret:
                provider.client_secret = data.client_secret
            await uow.flush()
            return provider_to_dto(provider)

    async def toggle_provider(self, name: str) -> OAuthProviderDTO:
        async with self._transaction() as uow:
            provider = await self._find_provider(uow, name)
            next_enabled = not provider.enabled
            if next_enabled and not provider.client_id.strip():
                msg = "Configure Client ID before enabling this provider."
                raise OAuthProviderValidationError(msg)
            provider.enabled = next_enabled
            await uow.flush()
            return provider_to_dto(provider)

    async def create_custom(self, data: CustomOAuthProviderPayload) -> OAuthProviderDTO:
        slug = validate_provider_slug(data.name)
        validated = validate_custom_provider_fields(data)
        async with self._transaction() as uow:
            if await uow.oauth_providers.exists(OAuthProviderNameSpecification(slug)):
                raise OAuthProviderAlreadyExistsError
            provider = OAuthProvider(
                name=slug,
                is_custom=True,
                client_secret=data.client_secret.strip(),
            )
            self._apply_custom_fields(provider, validated, data)
            await uow.oauth_providers.add(provider)
            await uow.flush()
            return provider_to_dto(provider)

    async def update_custom(self, slug: str, data: CustomOAuthProviderPayload) -> OAuthProviderDTO:
        validated = validate_custom_provider_fields(data)
        async with self._transaction() as uow:
            provider = await self._find_provider(uow, slug)
            if not provider.is_custom:
                msg = "Built-in providers cannot be edited as custom providers."
                raise OAuthProviderValidationError(msg)
            if data.client_secret:
                provider.client_secret = data.client_secret.strip()
            self._apply_custom_fields(provider, validated, data)
            await uow.flush()
            return provider_to_dto(provider)

    async def delete_custom(self, slug: str) -> None:
        async with self._transaction() as uow:
            provider = await self._find_provider(uow, slug)
            if not provider.is_custom:
                msg = "Built-in providers cannot be deleted."
                raise OAuthProviderValidationError(msg)
            await uow.oauth_providers.delete(provider)
            await uow.flush()

    @staticmethod
    async def _find_provider(uow: SQLAlchemyUOW, name: str) -> OAuthProvider:
        try:
            return await uow.oauth_providers.find(OAuthProviderNameSpecification(name))
        except NoResultFoundError as e:
            raise OAuthProviderNotFoundError from e

    @staticmethod
    async def _ensure_builtin_providers(uow: SQLAlchemyUOW, rows: list[OAuthProvider]) -> list[OAuthProvider]:
        by_name = {row.name: row for row in rows}
        builtins: list[OAuthProvider] = []
        dirty = False
        for name in OAUTH_PROVIDER_NAMES:
            preset = BUILTIN_PROVIDER_PRESETS.get(name, {})
            provider = by_name.get(name)
            if provider is None:
                provider = OAuthProvider(
                    name=name,
                    enabled=False,
                    client_id="",
                    client_secret="",
                    is_custom=False,
                    **preset,
                )
                await uow.oauth_providers.add(provider)
                dirty = True
            else:
                for attr, default_value in preset.items():
                    if getattr(provider, attr) is None:
                        setattr(provider, attr, default_value)
                        dirty = True
            builtins.append(provider)
        if dirty:
            await uow.flush()
        return builtins

    @staticmethod
    def _apply_custom_fields(
        provider: OAuthProvider,
        validated: ValidatedCustomProviderFields,
        data: CustomOAuthProviderPayload,
    ) -> None:
        provider.display_name = validated.display_name
        provider.enabled = data.enabled
        provider.client_id = validated.client_id
        provider.issuer_url = validated.issuer_url
        provider.authorization_url = validated.authorization_url
        provider.token_url = validated.token_url
        provider.userinfo_url = validated.userinfo_url
        provider.jwks_uri = validated.jwks_uri
        provider.scopes = validated.scopes
        provider.use_pkce = data.use_pkce
        provider.icon_url = validated.icon_url
        provider.button_color = validated.button_color
        provider.token_mapping = validated.token_mapping
        provider.userinfo_mapping = validated.userinfo_mapping
