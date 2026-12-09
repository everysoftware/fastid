from fastid.admin.views.entities import (
    NotificationAdmin,
    OAuthAccountAdmin,
    PermissionAdmin,
    RoleAdmin,
    UserAdmin,
)
from fastid.core.i18n import CATALOGS
from fastid.settings.constants import SETTING_DEFINITIONS


def test_all_system_settings_have_russian_translations() -> None:
    ru = CATALOGS["ru"]
    missing: list[str] = []
    for definition in SETTING_DEFINITIONS:
        missing.extend(
            f"{definition.key}: {text!r}"
            for text in (definition.section, definition.label, definition.description)
            if text and text not in ru
        )
        missing.extend(
            f"{definition.key} option: {option.label!r}"
            for option in definition.options
            if option.label and option.label not in ru
        )
    assert missing == [], f"Missing Russian translations for settings: {missing}"


def test_all_entity_admin_views_have_russian_translations() -> None:
    ru = CATALOGS["ru"]
    missing: list[str] = []
    for view_cls in (UserAdmin, RoleAdmin, PermissionAdmin, OAuthAccountAdmin, NotificationAdmin):
        for attr in ("name", "name_plural", "category"):
            val = getattr(view_cls, attr, None)
            if isinstance(val, str) and val and val not in ru:
                missing.append(f"{view_cls.__name__}.{attr}: {val!r}")
    assert missing == [], f"Missing Russian translations for admin views: {missing}"
