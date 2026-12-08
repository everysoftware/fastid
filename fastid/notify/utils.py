import json
import secrets
from collections.abc import Iterable
from pathlib import Path
from typing import TYPE_CHECKING

from fastid.auth.schemas import Contact, ContactType
from fastid.core.config import branding_settings
from fastid.notify.exceptions import WrongCodeError
from fastid.notify.models import EmailTemplate, TelegramTemplate
from fastid.notify.schemas import UserAction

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


def resolve_valid_verify_contacts(
    user: "User",
    *,
    expected_contact: str | None = None,
    allow_current_contact: bool = False,
) -> set[str]:
    """Return the set of normalized contact identifiers accepted for a verify token."""
    if expected_contact is None:
        return {resolve_user_contact(user)}
    contacts = {expected_contact.strip().lower()}
    if allow_current_contact:
        contacts.add(resolve_user_contact(user))
    return contacts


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


def verify_stored_otp(
    stored: str,
    code: str,
    *,
    expected_action: UserAction | None = None,
    expected_contact: str | None = None,
) -> None:
    """Validate a stored OTP payload (JSON record or legacy code) against input."""
    if not stored.startswith("{"):
        if not secrets.compare_digest(stored, code):
            raise WrongCodeError
        return

    try:
        record = json.loads(stored)
    except json.JSONDecodeError as e:
        raise WrongCodeError from e
    user_code = record.get("code")
    if not isinstance(user_code, str) or not secrets.compare_digest(user_code, code):
        raise WrongCodeError
    if expected_action is not None and record.get("action") != str(expected_action):
        raise WrongCodeError
    if expected_contact is not None and record.get("contact") != expected_contact.strip().lower():
        raise WrongCodeError
