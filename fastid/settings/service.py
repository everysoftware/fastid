from __future__ import annotations

from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Mapping

    from fastid.database.uow import SQLAlchemyUOW
from fastid.settings.constants import (
    BACKGROUND_ZONES,
    SETTING_DEFINITIONS,
    SETTING_DEFINITIONS_BY_KEY,
)
from fastid.settings.exceptions import BackgroundUploadError, SettingValidationError
from fastid.settings.models import SystemAsset, SystemSetting
from fastid.settings.repositories import (
    SystemAssetSlugSpecification,
    SystemSettingKeySpecification,
    SystemSettingKeysSpecification,
)
from fastid.settings.schemas import (
    BackgroundAssetDTO,
    BackgroundZoneDTO,
    ResolvedSettingDTO,
    SettingGroup,
    SettingSource,
)
from fastid.settings.utils import (
    collect_group_setting_updates,
    deserialize_setting_value,
    is_env_overridden,
    runtime_settings,
    serialize_setting_value,
    validate_background_image,
)


class SystemSettingsService:
    def __init__(self, uow: SQLAlchemyUOW) -> None:
        self.uow = uow

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[SQLAlchemyUOW]:
        if self.uow.is_active:
            yield self.uow
        else:
            async with self.uow:
                yield self.uow

    async def refresh_cache(self) -> None:
        db_values: dict[str, Any] = {}
        asset_etags: dict[str, str] = {}
        async with self._transaction() as uow:
            rows = await uow.system_settings.list_all()
            assets = await uow.system_assets.list_all()
            for row in rows:
                definition = SETTING_DEFINITIONS_BY_KEY.get(row.key)
                if definition is None:
                    continue
                db_values[row.key] = deserialize_setting_value(definition, row.value)
            asset_etags = {asset.slug: asset.etag for asset in assets}

        runtime_settings.load_snapshot(db_values, asset_etags)

    async def get_resolved_group(self, group: SettingGroup) -> list[ResolvedSettingDTO]:
        await self.refresh_cache()
        result: list[ResolvedSettingDTO] = []
        for definition in SETTING_DEFINITIONS:
            if definition.group != group:
                continue
            value, source = runtime_settings.resolve(definition.key)
            env_locked = source == SettingSource.env
            is_secret_set = bool(value) if definition.is_secret else False
            display_value = "" if definition.is_secret else str(value if value is not None else "")
            result.append(
                ResolvedSettingDTO(
                    definition=definition,
                    value=value,
                    display_value=display_value,
                    source=source,
                    is_env_locked=env_locked,
                    is_secret_set=is_secret_set,
                )
            )
        return result

    async def get_background_zones(self) -> list[BackgroundZoneDTO]:
        await self.refresh_cache()
        zones: list[BackgroundZoneDTO] = []
        for zone, label, description in BACKGROUND_ZONES:
            type_key = f"appearance.{zone}_bg_type"
            color_key = f"appearance.{zone}_bg_color"
            preset_key = f"appearance.{zone}_bg_preset"
            url_key = f"appearance.{zone}_bg_url"
            upload_url = runtime_settings.get_background_asset_url(zone)
            zones.append(
                BackgroundZoneDTO(
                    zone=zone,
                    label=label,
                    description=description,
                    bg_type=runtime_settings.get_str(type_key),
                    bg_color=runtime_settings.get_str(color_key),
                    bg_preset=runtime_settings.get_str(preset_key),
                    bg_url=runtime_settings.get_str(url_key),
                    has_upload=upload_url is not None,
                    upload_url=upload_url,
                    is_env_locked=is_env_overridden(SETTING_DEFINITIONS_BY_KEY[type_key].env_var),
                )
            )
        return zones

    async def update_group(self, group: SettingGroup, submitted: Mapping[str, Any]) -> int:
        validated = collect_group_setting_updates(group, submitted)
        if not validated:
            return 0
        async with self._transaction() as uow:
            await self._apply_group_updates(uow, validated)
        return len(validated)

    @staticmethod
    async def _apply_group_updates(uow: SQLAlchemyUOW, validated: list[tuple[str, Any, bool]]) -> None:
        keys = [item[0] for item in validated]
        existing_rows = await uow.system_settings.list_all(SystemSettingKeysSpecification(keys))
        existing_by_key = {row.key: row for row in existing_rows}

        for key, value, is_secret in validated:
            definition = SETTING_DEFINITIONS_BY_KEY[key]
            serialized = serialize_setting_value(definition, value)
            if key in existing_by_key:
                existing_by_key[key].value = serialized
                existing_by_key[key].is_secret = is_secret
            else:
                await uow.system_settings.add(SystemSetting(key=key, value=serialized, is_secret=is_secret))
            runtime_settings.set_db_value(key, value)

    async def reset_key(self, key: str) -> None:
        definition = SETTING_DEFINITIONS_BY_KEY.get(key)
        if definition is None:
            msg = f"Unknown setting key: {key}"
            raise SettingValidationError(msg)
        if is_env_overridden(definition.env_var):
            return
        async with self._transaction() as uow:
            await uow.system_settings.delete_many(SystemSettingKeySpecification(key))
        runtime_settings.remove_db_value(key)

    async def reset_group(self, group: SettingGroup) -> int:
        keys = [d.key for d in SETTING_DEFINITIONS if d.group == group and not is_env_overridden(d.env_var)]
        if not keys:
            return 0
        async with self._transaction() as uow:
            deleted = await uow.system_settings.delete_many(SystemSettingKeysSpecification(keys))
        for key in keys:
            runtime_settings.remove_db_value(key)
        return deleted

    async def upload_background(self, zone: str, data: bytes) -> BackgroundAssetDTO:
        self._validate_background_zone(zone)
        content_type, etag = validate_background_image(data)
        slug = f"{zone}_background"

        async with self._transaction() as uow:
            await self._upsert_background_asset(uow, slug, content_type, data, etag)
            await self._sync_background_type_setting(uow, zone, "upload", create_if_missing=True)

        runtime_settings.set_asset_etag(slug, etag)
        return BackgroundAssetDTO(slug=slug, content_type=content_type, data=data, etag=etag)

    async def delete_background(self, zone: str) -> None:
        self._validate_background_zone(zone)
        slug = f"{zone}_background"
        bg_type_key = f"appearance.{zone}_bg_type"

        async with self._transaction() as uow:
            await uow.system_assets.delete_many(SystemAssetSlugSpecification(slug))
            if runtime_settings.get_str(bg_type_key) == "upload":
                await self._sync_background_type_setting(uow, zone, "default", create_if_missing=False)

        runtime_settings.remove_asset_etag(slug)

    @staticmethod
    def _validate_background_zone(zone: str) -> None:
        if zone not in {z[0] for z in BACKGROUND_ZONES}:
            msg = f"Unsupported background zone: {zone}"
            raise BackgroundUploadError(msg)

    @staticmethod
    async def _upsert_background_asset(
        uow: SQLAlchemyUOW,
        slug: str,
        content_type: str,
        data: bytes,
        etag: str,
    ) -> None:
        existing = await uow.system_assets.find_or_none(SystemAssetSlugSpecification(slug))
        if existing is not None:
            existing.content_type = content_type
            existing.data = data
            existing.etag = etag
            return
        await uow.system_assets.add(SystemAsset(slug=slug, content_type=content_type, data=data, etag=etag))

    @staticmethod
    async def _sync_background_type_setting(
        uow: SQLAlchemyUOW,
        zone: str,
        bg_type: str,
        *,
        create_if_missing: bool,
    ) -> None:
        bg_type_key = f"appearance.{zone}_bg_type"
        bg_type_def = SETTING_DEFINITIONS_BY_KEY[bg_type_key]
        if is_env_overridden(bg_type_def.env_var):
            return
        existing_setting = await uow.system_settings.find_or_none(SystemSettingKeySpecification(bg_type_key))
        serialized = serialize_setting_value(bg_type_def, bg_type)
        if existing_setting is not None:
            existing_setting.value = serialized
        elif create_if_missing:
            await uow.system_settings.add(SystemSetting(key=bg_type_key, value=serialized, is_secret=False))
        runtime_settings.set_db_value(bg_type_key, bg_type)

    async def get_background_asset(self, slug: str) -> BackgroundAssetDTO | None:
        async with self._transaction() as uow:
            asset = await uow.system_assets.find_or_none(SystemAssetSlugSpecification(slug))
            if asset is None:
                return None
            return BackgroundAssetDTO(
                slug=asset.slug,
                content_type=asset.content_type,
                data=asset.data,
                etag=asset.etag,
            )
