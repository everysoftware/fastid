from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING, Any, cast

from sqladmin import BaseView as SQLAdminBaseView
from sqladmin import expose
from sqladmin.authentication import login_required
from starlette.datastructures import FormData, UploadFile
from starlette.responses import RedirectResponse, Response

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
    from starlette.requests import Request

from fastid.admin.views.tools import get_admin_csrf, is_valid_csrf
from fastid.core.i18n import translate
from fastid.database.uow import SQLAlchemyUOW
from fastid.settings.constants import (
    BACKGROUND_PRESET_OPTIONS,
    BACKGROUND_PRESET_STYLES,
    BACKGROUND_TYPE_OPTIONS,
    SETTING_GROUP_META,
)
from fastid.settings.exceptions import BackgroundUploadError, SettingValidationError
from fastid.settings.schemas import ResolvedSettingDTO, SettingGroup
from fastid.settings.service import SystemSettingsService


def _parse_group(raw: str | None) -> SettingGroup:
    if raw:
        try:
            return SettingGroup(raw)
        except ValueError:
            pass
    return SettingGroup.auth


def _group_sections(
    items: list[ResolvedSettingDTO],
    *,
    exclude_prefix: str | None = None,
) -> list[tuple[str, list[ResolvedSettingDTO]]]:
    sections: OrderedDict[str, list[ResolvedSettingDTO]] = OrderedDict()
    for item in items:
        if exclude_prefix and item.definition.key.startswith(exclude_prefix):
            continue
        sections.setdefault(item.definition.section, []).append(item)
    return list(sections.items())


class SystemSettingsView(SQLAdminBaseView):
    name = "System Settings"
    icon = "fa-solid fa-sliders"
    category = "Settings"
    category_icon = "fa-solid fa-star"

    def _service(self) -> SystemSettingsService:
        session_maker = cast("async_sessionmaker[AsyncSession]", self._admin_ref.session_maker)
        return SystemSettingsService(SQLAlchemyUOW(session_maker))

    async def _render(
        self,
        request: Request,
        group: SettingGroup,
        *,
        success: str | None = None,
        error: str | None = None,
    ) -> Response:
        service = self._service()
        resolved = await service.get_resolved_group(group)
        bg_zones = await service.get_background_zones() if group == SettingGroup.appearance else []

        # On Appearance tab, background zone settings are rendered in the dedicated Backgrounds editor.
        exclude_bg = "appearance." if group == SettingGroup.appearance else None
        sections = _group_sections(resolved)
        if exclude_bg is not None:
            sections = [(sec, [item for item in items if "_bg_" not in item.definition.key]) for sec, items in sections]
            sections = [(sec, items) for sec, items in sections if items]

        tabs = [
            {
                "id": grp.value,
                "label": label,
                "description": desc,
                "icon": icon,
                "active": grp == group,
            }
            for grp, label, desc, icon in SETTING_GROUP_META
        ]
        active_tab = next(t for t in tabs if t["active"])

        return await self.templates.TemplateResponse(
            request,
            "sqladmin/system_settings.html",
            {
                "title": "System Settings",
                "subtitle": active_tab["description"],
                "tabs": tabs,
                "active_tab": active_tab,
                "group": group.value,
                "sections": sections,
                "bg_zones": bg_zones,
                "bg_type_options": BACKGROUND_TYPE_OPTIONS,
                "bg_preset_options": BACKGROUND_PRESET_OPTIONS,
                "bg_preset_styles": BACKGROUND_PRESET_STYLES,
                "csrf_token": get_admin_csrf(request),
                "success": success,
                "error": error,
            },
        )

    async def _handle_post_action(
        self,
        group: SettingGroup,
        action: str,
        form: FormData,
    ) -> tuple[str | None, str | None]:
        service = self._service()
        if action == "reset_group":
            count = await service.reset_group(group)
            msg = (
                translate("Reset %(n)s setting(s) to default values.", n=count)
                if count
                else translate("No database overrides to reset in this section.")
            )
            return msg, None

        if action == "reset_key":
            await service.reset_key(str(form.get("key") or ""))
            return translate("Setting reset to default."), None

        if action == "upload_bg":
            zone = str(form.get("zone") or "")
            file_field = form.get("background_file")
            if not isinstance(file_field, UploadFile):
                return None, translate("Please choose an image file to upload.")
            await service.upload_background(zone, await file_field.read())
            return translate("Background image uploaded and activated."), None

        if action == "delete_bg":
            await service.delete_background(str(form.get("zone") or ""))
            return translate("Uploaded background image removed."), None

        submitted: dict[str, Any] = {}
        for field_name, field_value in form.multi_items():
            if field_name.startswith("setting__"):
                submitted[field_name.removeprefix("setting__")] = field_value

        updated = await service.update_group(group, submitted)
        msg = (
            translate("Saved %(n)s setting(s). Changes are active immediately.", n=updated)
            if updated
            else translate("No editable settings were changed.")
        )
        return msg, None

    @expose("/system-settings", methods=["GET", "POST"])
    @login_required
    async def system_settings_page(self, request: Request) -> Response:
        group = _parse_group(request.query_params.get("tab"))

        if request.method == "GET":
            return await self._render(request, group)

        form = await request.form()
        group = _parse_group(str(form.get("group") or group.value))

        if not is_valid_csrf(request, str(form.get("csrf_token", ""))):
            return await self._render(
                request,
                group,
                error=translate("Invalid CSRF token. Please reload the page and try again."),
            )

        action = str(form.get("action") or "save")
        try:
            success, error = await self._handle_post_action(group, action, form)
        except (SettingValidationError, BackgroundUploadError) as exc:
            return await self._render(request, group, error=str(exc))
        return await self._render(request, group, success=success, error=error)

    @expose("/system-settings/redirect", methods=["GET"])
    @login_required
    async def system_settings_redirect(self, request: Request) -> Response:
        return RedirectResponse(url=str(request.url_for("admin:system_settings_page")))
