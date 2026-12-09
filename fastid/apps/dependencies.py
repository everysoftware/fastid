from typing import Annotated
from uuid import UUID

from fastapi import Depends

from fastid.apps.models import App
from fastid.apps.use_cases import AppUseCases

AppsDep = Annotated[AppUseCases, Depends()]


async def get_app(service: AppsDep, app_id: UUID) -> App:
    return await service.get(app_id)
