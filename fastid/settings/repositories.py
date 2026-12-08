from collections.abc import Sequence

from sqlalchemy import ColumnElement

from fastid.database.repository import SQLAlchemyRepository
from fastid.database.specification import ClauseSpecification
from fastid.settings.models import SystemAsset, SystemSetting


class SystemSettingRepository(SQLAlchemyRepository[SystemSetting]):
    model_type = SystemSetting


class SystemAssetRepository(SQLAlchemyRepository[SystemAsset]):
    model_type = SystemAsset


class SystemSettingKeySpecification(ClauseSpecification):
    def __init__(self, key: str) -> None:
        self.key = key

    def to_clause(self) -> ColumnElement[bool]:
        return SystemSetting.key == self.key


class SystemSettingKeysSpecification(ClauseSpecification):
    def __init__(self, keys: Sequence[str]) -> None:
        self.keys = tuple(keys)

    def to_clause(self) -> ColumnElement[bool]:
        return SystemSetting.key.in_(self.keys)


class SystemAssetSlugSpecification(ClauseSpecification):
    def __init__(self, slug: str) -> None:
        self.slug = slug

    def to_clause(self) -> ColumnElement[bool]:
        return SystemAsset.slug == self.slug
