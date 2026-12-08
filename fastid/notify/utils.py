from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from fastid.auth.schemas import Contact, ContactType
from fastid.core.config import branding_settings
from fastid.notify.models import EmailTemplate, TelegramTemplate

if TYPE_CHECKING:
    from fastid.auth.models import User


def format_otp_contact(contact: Contact) -> str:
    """Return a canonical identifier string for an OTP delivery contact."""
    if contact.type == ContactType.email:
        return str(contact.recipient["email"]).strip().lower()
    if contact.type == ContactType.telegram:
        return f"telegram:{contact.recipient['telegram_id']}"
    return str(contact.recipient)


def resolve_user_contact(user: "User", email: str | None = None) -> str:
    """Return the normalized contact identifier bound to a verification token."""
    if email is not None:
        return email.strip().lower()
    if user.email:
        return user.email.strip().lower()
    if user.telegram_id is not None:
        return f"telegram:{user.telegram_id}"
    return str(user.id)


def collect_email_templates() -> Iterable[EmailTemplate]:
    with Path("templates/notifications/html/base.html").open() as f:
        base = EmailTemplate(slug="base", subject="Base", source=f.read())
    with Path("templates/notifications/html/code.html").open() as f:
        code = EmailTemplate(slug="code", subject="Your verification code", source=f.read())
    with Path("templates/notifications/html/welcome.html").open() as f:
        welcome = EmailTemplate(slug="welcome", subject=f"Welcome to {branding_settings.title}", source=f.read())
    return [base, code, welcome]


def collect_telegram_templates() -> Iterable[TelegramTemplate]:
    with Path("templates/notifications/md/code.md").open() as f:
        code = TelegramTemplate(slug="code", source=f.read())
    with Path("templates/notifications/md/welcome.md").open() as f:
        welcome = TelegramTemplate(slug="welcome", source=f.read())
    return [code, welcome]
