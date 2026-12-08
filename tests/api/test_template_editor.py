import json

from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette import status

from fastid.database.models import EmailTemplate, TelegramTemplate
from tests.api.test_admin import _extract_csrf, _login_admin


async def test_template_editor_requires_authentication(admin_client: AsyncClient) -> None:
    for path in ("/admin/template-editor", "/admin/email-template/action/open-editor"):
        response = await admin_client.get(path, follow_redirects=False)
        assert response.status_code == status.HTTP_302_FOUND
        assert "/admin/login" in response.headers["location"]
    preview = await admin_client.post("/admin/template-editor/preview", json={"channel": "email", "source": "hi"})
    assert preview.status_code == status.HTTP_302_FOUND


async def test_template_editor_email_save_and_preview(
    admin_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/template-editor?channel=email&new=1")
    assert page.status_code == status.HTTP_200_OK
    csrf = _extract_csrf(page.text)

    # Preview with base inheritance
    preview = await admin_client.post(
        "/admin/template-editor/preview",
        json={
            "csrf_token": csrf,
            "channel": "email",
            "slug": "invite",
            "subject": "Invite for {{ user.first_name }}",
            "source": "{% extends base %}{% block content %}<p>Hi {{ user.first_name }}, code: {{ code }}</p>{% endblock %}",
            "context": json.dumps({"code": "991122", "user": {"first_name": "Elena"}}),
        },
    )
    assert preview.status_code == status.HTTP_200_OK
    body = preview.json()
    assert body["ok"] is True
    assert body["subject"] == "Invite for Elena"
    assert "Hi Elena, code: 991122" in body["rendered"]

    # Syntax error returns structured error
    bad_preview = await admin_client.post(
        "/admin/template-editor/preview",
        json={
            "csrf_token": csrf,
            "channel": "email",
            "slug": "invite",
            "subject": "Test",
            "source": "{% if unclosed %}",
            "context": "{}",
        },
    )
    assert bad_preview.status_code == status.HTTP_200_OK
    assert bad_preview.json()["ok"] is False

    # Missing CSRF rejected on preview
    no_csrf = await admin_client.post(
        "/admin/template-editor/preview",
        json={"csrf_token": "wrong", "channel": "email", "source": "<p>x</p>"},
    )
    assert no_csrf.status_code == status.HTTP_403_FORBIDDEN

    # Save new email template
    saved = await admin_client.post(
        "/admin/template-editor?channel=email",
        data={
            "csrf_token": csrf,
            "channel": "email",
            "template_id": "",
            "action": "save",
            "slug": "invite-mail",
            "subject": "Welcome {{ user.first_name }}",
            "source": "{% extends base %}{% block content %}<p>Hello {{ user.first_name }}</p>{% endblock %}",
            "context": "{}",
        },
    )
    assert saved.status_code == status.HTTP_200_OK
    assert "invite-mail" in saved.text

    async with session_factory() as session:
        tpl = (await session.execute(select(EmailTemplate).where(EmailTemplate.slug == "invite-mail"))).scalar_one()
        assert tpl.subject == "Welcome {{ user.first_name }}"


async def test_template_editor_telegram_save_and_preview(
    admin_client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    await _login_admin(admin_client)
    page = await admin_client.get("/admin/template-editor?channel=telegram&new=1")
    assert page.status_code == status.HTTP_200_OK
    csrf = _extract_csrf(page.text)

    preview = await admin_client.post(
        "/admin/template-editor/preview",
        json={
            "csrf_token": csrf,
            "channel": "telegram",
            "slug": "alert",
            "source": "Code for *{{ user.first_name }}*: `{{ code }}`",
            "context": json.dumps({"code": "123456", "user": {"first_name": "Ivan"}}),
        },
    )
    assert preview.status_code == status.HTTP_200_OK
    assert preview.json() == {"ok": True, "rendered": "Code for *Ivan*: `123456`", "subject": ""}

    saved = await admin_client.post(
        "/admin/template-editor?channel=telegram",
        data={
            "csrf_token": csrf,
            "channel": "telegram",
            "template_id": "",
            "action": "save",
            "slug": "tg-alert",
            "source": "Alert: `{{ code }}`",
            "context": "{}",
        },
    )
    assert saved.status_code == status.HTTP_200_OK
    async with session_factory() as session:
        tpl = (await session.execute(select(TelegramTemplate).where(TelegramTemplate.slug == "tg-alert"))).scalar_one()
        assert tpl.source == "Alert: `{{ code }}`"
