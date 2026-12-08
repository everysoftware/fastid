import smtplib
from typing import Annotated

from fastapi import Depends

from fastid.email.client import MailClient
from fastid.settings.utils import runtime_settings


def create_smtp_client() -> smtplib.SMTP | None:
    """Create a configured SMTP connection, or return None when SMTP is disabled."""
    if not runtime_settings.is_smtp_enabled():
        return None
    host = runtime_settings.get_str("email.smtp_host").strip()
    port = runtime_settings.get_int("email.smtp_port")
    server: smtplib.SMTP = (
        smtplib.SMTP_SSL(host, port) if runtime_settings.get_bool("email.smtp_ssl") else smtplib.SMTP(host, port)
    )
    if runtime_settings.get_bool("email.smtp_auth"):
        server.login(
            runtime_settings.get_str("email.smtp_username"),
            runtime_settings.get_str("email.smtp_password"),
        )
    return server


def get_smtp() -> smtplib.SMTP | None:
    """Return an optional pre-built SMTP client; production connects lazily on send."""
    return None


def get_mail(server: Annotated[smtplib.SMTP | None, Depends(get_smtp)]) -> MailClient:
    return MailClient(
        server,
        mail_from=runtime_settings.get_smtp_from(),
        client_factory=create_smtp_client,
    )


MailDep = Annotated[MailClient, Depends(get_mail)]
