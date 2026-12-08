from typing import Annotated

from fastapi import Depends

from fastid.database.dependencies import UOWRawDep
from fastid.database.uow import SQLAlchemyUOW
from fastid.settings.service import SystemSettingsService


async def get_system_settings_service(uow: UOWRawDep) -> SystemSettingsService:
    return SystemSettingsService(SQLAlchemyUOW(uow.session_factory))


SystemSettingsDep = Annotated[SystemSettingsService, Depends(get_system_settings_service)]
