import json
import re
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from jinja2 import TemplateError
from jinja2.sandbox import SandboxedEnvironment
from sqladmin import BaseView as SQLAdminBaseView
from sqladmin import expose
from sqladmin.authentication import login_required
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from fastid.admin.views.tools import get_admin_csrf, is_valid_csrf
from fastid.core.config import branding_settings
from fastid.core.i18n import translate
from fastid.database.models import EmailTemplate, TelegramTemplate
from fastid.notify.utils import collect_email_templates, collect_telegram_templates

CHANNELS = {"email", "telegram"}
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")

DEFAULT_SAMPLE_CONTEXT: dict[str, Any] = {
    "code": "482916",
    "link": "https://fastid.example.com/profile",
    "user": {
        "first_name": "Dmitrii",
        "last_name": "Skripov",
        "email": "dmitrii@example.com",
        "display_name": "Dmitrii Skripov",
    },
}

DEFAULT_EMAIL_SOURCE = (
    "{% extends base %}\n\n"
    "{% block content %}\n"
    "    <p>Hello, {{ user.first_name }}!</p>\n"
    "    <p>Your verification code:</p>\n"
    '    <p style="font-size: 24px; font-weight: bold;">{{ code }}</p>\n'
    "{% endblock %}\n"
)

DEFAULT_TELEGRAM_SOURCE = "Hello, *{{ user.first_name }}*!\n\nYour verification code: `{{ code }}`"


@dataclass
class EditorState:
    channel: str
    selected_id: str | None = None
    is_new: bool = False
    form_values: dict[str, str] | None = None
    error: str | None = None
    success: str | None = None


def _build_sandbox_env() -> SandboxedEnvironment:
    env = SandboxedEnvironment(autoescape=True)
    env.globals["from_name"] = branding_settings.notify_from
    env.globals["_"] = translate
    return env


def _to_namespace(value: Any) -> Any:
    if isinstance(value, dict):
        return SimpleNamespace(**{k: _to_namespace(v) for k, v in value.items()})
    if isinstance(value, list):
        return [_to_namespace(item) for item in value]
    return value


def _parse_context_json(raw: str) -> tuple[dict[str, Any], str | None]:
    text = raw.strip()
    if not text:
        return dict(DEFAULT_SAMPLE_CONTEXT), None
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return {}, translate("Invalid preview JSON context: %(err)s", err=exc.msg)
    if not isinstance(parsed, dict):
        return {}, translate("Preview context must be a JSON object.")
    return parsed, None


def _default_templates_map(channel: str) -> dict[str, EmailTemplate | TelegramTemplate]:
    if channel == "email":
        return {tpl.slug: tpl for tpl in collect_email_templates()}
    return {tpl.slug: tpl for tpl in collect_telegram_templates()}


def _validate_template_input(channel: str, slug: str, subject: str, source: str) -> str | None:
    if not SLUG_RE.match(slug):
        return translate("Slug must contain lowercase letters, digits, hyphens, or underscores.")
    if channel == "email" and not subject:
        return translate("Email subject is required.")
    if not source.strip():
        return translate("Template source cannot be empty.")
    try:
        env = _build_sandbox_env()
        env.parse(source)
        if channel == "email":
            env.parse(subject)
    except TemplateError as exc:
        return translate("Template syntax error: %(err)s", err=str(exc))
    return None


class TemplateEditorView(SQLAdminBaseView):
    name = "Template Editor"
    icon = "fa-solid fa-pen-ruler"
    category = "Settings"
    category_icon = "fa-solid fa-star"

    async def _load_templates(self, channel: str) -> list[EmailTemplate] | list[TelegramTemplate]:
        async with self._admin_ref.session_maker() as session:
            if channel == "email":
                result = await session.execute(select(EmailTemplate).order_by(EmailTemplate.slug.asc()))
                return list(result.scalars().all())
            result = await session.execute(select(TelegramTemplate).order_by(TelegramTemplate.slug.asc()))
            return list(result.scalars().all())

    async def _get_base_email_source(self) -> str:
        async with self._admin_ref.session_maker() as session:
            result = await session.execute(select(EmailTemplate).where(EmailTemplate.slug == "base"))
            base = result.scalar_one_or_none()
            if base is not None:
                return str(base.source)
        defaults = _default_templates_map("email")
        default_base = defaults.get("base")
        return default_base.source if default_base is not None else "{% block content %}{% endblock %}"

    async def _render_preview_payload(
        self,
        *,
        channel: str,
        slug: str,
        subject: str,
        source: str,
        context_raw: str,
    ) -> tuple[dict[str, Any], int]:
        ctx_dict, ctx_err = _parse_context_json(context_raw)
        if ctx_err is not None:
            return {"ok": False, "error": ctx_err}, 200

        render_ctx: dict[str, Any] = {key: _to_namespace(val) for key, val in ctx_dict.items()}
        env = _build_sandbox_env()

        try:
            rendered_subject = env.from_string(subject).render(**render_ctx) if channel == "email" else ""
            if channel == "email" and slug != "base":
                base_tpl = env.from_string(await self._get_base_email_source())
                rendered = env.from_string(source).render(base=base_tpl, **render_ctx)
            else:
                rendered = env.from_string(source).render(**render_ctx)
        except (TemplateError, TypeError, ValueError, KeyError, AttributeError) as exc:
            return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}, 200

        return {"ok": True, "rendered": rendered, "subject": rendered_subject}, 200

    async def _save_template(
        self,
        *,
        channel: str,
        template_id: str,
        slug: str,
        subject: str,
        source: str,
    ) -> str:
        async with self._admin_ref.session_maker() as session:
            if channel == "email":
                record: EmailTemplate | TelegramTemplate | None = (
                    await session.get(EmailTemplate, template_id) if template_id else None
                )
                if record is None:
                    record = EmailTemplate(slug=slug, subject=subject, source=source)
                    session.add(record)
                else:
                    assert isinstance(record, EmailTemplate)
                    record.slug = slug
                    record.subject = subject
                    record.source = source
            else:
                record = await session.get(TelegramTemplate, template_id) if template_id else None
                if record is None:
                    record = TelegramTemplate(slug=slug, source=source)
                    session.add(record)
                else:
                    record.slug = slug
                    record.source = source
            await session.commit()
            await session.refresh(record)
            return str(record.id)

    async def _render_page(self, request: Request, state: EditorState) -> Response:
        templates_list = await self._load_templates(state.channel)
        defaults_map = _default_templates_map(state.channel)

        selected: EmailTemplate | TelegramTemplate | None = None
        if not state.is_new:
            if state.selected_id:
                selected = next((item for item in templates_list if str(item.id) == state.selected_id), None)
            if selected is None and templates_list:
                selected = templates_list[0]

        form_values = state.form_values
        if form_values is None:
            if state.is_new or selected is None:
                form_values = {
                    "id": "",
                    "slug": "",
                    "subject": "" if state.channel == "telegram" else f"Notification from {branding_settings.title}",
                    "source": DEFAULT_EMAIL_SOURCE if state.channel == "email" else DEFAULT_TELEGRAM_SOURCE,
                    "context": json.dumps(DEFAULT_SAMPLE_CONTEXT, indent=2),
                }
            else:
                form_values = {
                    "id": str(selected.id),
                    "slug": selected.slug,
                    "subject": selected.subject if isinstance(selected, EmailTemplate) else "",
                    "source": selected.source,
                    "context": json.dumps(DEFAULT_SAMPLE_CONTEXT, indent=2),
                }

        return await self.templates.TemplateResponse(
            request,
            "sqladmin/template_editor.html",
            {
                "title": translate("Template Editor"),
                "subtitle": translate("Visual editor and live preview for Email and Telegram templates"),
                "channel": state.channel,
                "templates_list": templates_list,
                "selected": selected,
                "is_new": state.is_new or selected is None,
                "form_values": form_values,
                "has_default": form_values["slug"] in defaults_map,
                "from_name": branding_settings.notify_from,
                "csrf_token": get_admin_csrf(request),
                "error": state.error,
                "success": state.success,
            },
        )

    async def _handle_post(self, request: Request, default_channel: str) -> EditorState:
        form = await request.form()
        raw_channel = str(form.get("channel", default_channel))
        channel = raw_channel if raw_channel in CHANNELS else "email"
        action = str(form.get("action", "save"))
        template_id = str(form.get("template_id", "")).strip()
        slug = str(form.get("slug", "")).strip()
        subject = str(form.get("subject", "")).strip()
        source = str(form.get("source", ""))
        context_raw = str(form.get("context", ""))

        form_values = {
            "id": template_id,
            "slug": slug,
            "subject": subject,
            "source": source,
            "context": context_raw or json.dumps(DEFAULT_SAMPLE_CONTEXT, indent=2),
        }
        state = EditorState(
            channel=channel, selected_id=template_id or None, is_new=not template_id, form_values=form_values
        )

        if not is_valid_csrf(request, str(form.get("csrf_token", ""))):
            state.error = translate("Invalid or expired CSRF token. Please refresh the page and try again.")
            return state

        if action == "reset":
            default_tpl = _default_templates_map(channel).get(slug)
            if default_tpl is None:
                state.error = translate("No built-in default template exists for this slug.")
                return state
            form_values["source"] = default_tpl.source
            if isinstance(default_tpl, EmailTemplate):
                form_values["subject"] = default_tpl.subject
            state.success = translate("Loaded built-in default content. Click Save to apply changes.")
            return state

        validation_error = _validate_template_input(channel, slug, subject, source)
        if validation_error is not None:
            state.error = validation_error
            return state

        try:
            saved_id = await self._save_template(
                channel=channel, template_id=template_id, slug=slug, subject=subject, source=source
            )
        except IntegrityError:
            state.error = translate("A template with slug '%(slug)s' already exists.", slug=slug)
            return state

        form_values["id"] = saved_id
        state.selected_id = saved_id
        state.is_new = False
        state.success = translate("Template '%(slug)s' saved.", slug=slug)
        return state

    @expose("/template-editor", methods=["GET", "POST"])
    @login_required
    async def template_editor(self, request: Request) -> Response:
        raw_channel = request.query_params.get("channel", "email")
        channel = raw_channel if raw_channel in CHANNELS else "email"
        if request.method == "GET":
            state = EditorState(
                channel=channel,
                selected_id=request.query_params.get("template_id"),
                is_new=request.query_params.get("new") == "1",
            )
            return await self._render_page(request, state)

        state = await self._handle_post(request, channel)
        return await self._render_page(request, state)

    @expose("/template-editor/preview", methods=["POST"])
    @login_required
    async def template_preview(self, request: Request) -> Response:
        try:
            payload = await request.json()
        except (ValueError, TypeError):
            return JSONResponse({"ok": False, "error": translate("Invalid request payload.")}, status_code=400)

        if not isinstance(payload, dict) or not is_valid_csrf(request, str(payload.get("csrf_token", ""))):
            return JSONResponse({"ok": False, "error": translate("Invalid or expired CSRF token.")}, status_code=403)

        raw_channel = str(payload.get("channel", "email"))
        channel = raw_channel if raw_channel in CHANNELS else "email"
        body, status = await self._render_preview_payload(
            channel=channel,
            slug=str(payload.get("slug", "")).strip(),
            subject=str(payload.get("subject", "")),
            source=str(payload.get("source", "")),
            context_raw=str(payload.get("context", "")),
        )
        return JSONResponse(body, status_code=status)
