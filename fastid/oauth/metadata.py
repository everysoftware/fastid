from typing import Annotated

from fastapi import Depends

from fastid.core.config import core_settings
from fastid.core.urls import join_url_path
from fastid.database.dependencies import UOWDep
from fastid.database.schemas import Sorting
from fastid.oauth.constants import BUILTIN_PROVIDER_SPECS, DEFAULT_CUSTOM_BUTTON_COLOR
from fastid.oauth.schemas import UIProviderMeta, UIProviderMetaEntry

UI_META = UIProviderMeta()

BASE_OAUTH_URL = join_url_path(core_settings.api_path, "oauth")
BASE_AUTHORIZATION_URL = f"{BASE_OAUTH_URL}/login"
BASE_REVOKE_URL = f"{BASE_OAUTH_URL}/revoke"

for _name in ("google", "telegram", "yandex", "vk"):
    _spec = BUILTIN_PROVIDER_SPECS[_name]
    UI_META.providers[_name] = UIProviderMetaEntry(
        name=_name,
        title=_spec["title"],
        display_name=_spec["title"],
        icon=_spec["icon"],
        color=_spec["color"],
        button_color=_spec["color"],
        is_custom=False,
        authorization_url=f"{BASE_AUTHORIZATION_URL}/{_name}",
        revoke_url=f"{BASE_REVOKE_URL}/{_name}",
        enabled=False,
    )


async def get_ui_meta(uow: UOWDep) -> UIProviderMeta:
    meta = UI_META.model_copy(deep=True)
    providers = await uow.oauth_providers.list_all(sorting=Sorting(field="created_at", order="asc"))
    by_name = {provider.name: provider for provider in providers}

    for name, entry in meta.providers.items():
        if (db_provider := by_name.get(name)) is not None:
            entry.enabled = db_provider.enabled

    for provider in sorted(
        (item for item in providers if item.is_custom and item.name not in meta.providers),
        key=lambda item: (item.display_name or item.name).lower(),
    ):
        title = provider.display_name or provider.name.title()
        color = provider.button_color or DEFAULT_CUSTOM_BUTTON_COLOR
        meta.providers[provider.name] = UIProviderMetaEntry(
            name=provider.name,
            title=title,
            display_name=title,
            icon="",
            icon_url=provider.icon_url,
            color=color,
            button_color=color,
            is_custom=True,
            authorization_url=f"{BASE_AUTHORIZATION_URL}/{provider.name}",
            revoke_url=f"{BASE_REVOKE_URL}/{provider.name}",
            enabled=provider.enabled,
        )
    return meta


ProvidersMetaDep = Annotated[UIProviderMeta, Depends(get_ui_meta)]
