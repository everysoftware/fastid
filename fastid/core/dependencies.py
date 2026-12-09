from typing import Annotated

from fastapi import Depends, Request

from fastid.core.config import CoreSettings, branding_settings, core_settings
from fastid.core.logging.config import config_dict
from fastid.core.logging.provider import LogProvider

log_provider = LogProvider(config_dict)
log = log_provider.logger(branding_settings.service_name)


async def get_core_settings() -> CoreSettings:
    return core_settings


async def get_server_url(
    request: Request,
    settings: CoreSettings = Depends(get_core_settings),
) -> str:
    from fastid.settings.utils import runtime_settings

    runtime_public_url = runtime_settings.get_str("core.public_url").strip()
    if runtime_public_url:
        return runtime_public_url.rstrip("/")
    if settings.public_url is not None:
        return settings.public_url.rstrip("/")
    if runtime_settings.get_bool("core.behind_proxy") and settings.behind_proxy:
        forwarded_host = request.headers.get("X-Forwarded-Host")
        forwarded_proto = request.headers.get("X-Forwarded-Proto", "http")
        if forwarded_host:
            return f"{forwarded_proto}://{forwarded_host}"
    base_url = str(request.base_url).rstrip("/")
    root_path = str(request.scope.get("root_path", "")).rstrip("/")
    if root_path and base_url.endswith(root_path):
        return base_url[: -len(root_path)]
    return base_url


ServerURLDep = Annotated[str, Depends(get_server_url)]
