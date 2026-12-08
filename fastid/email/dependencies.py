import smtplib
from typing import Annotated

from fastapi import Depends

from fastid.email.client import MailClient
from fastid.settings.utils import runtime_settings


def get_smtp() -> smtplib.SMTP:
    host = runtime_settings.get_str("email.smtp_host")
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


def get_mail(server: Annotated[smtplib.SMTP, Depends(get_smtp)]) -> MailClient:
    return MailClient(
        server,
        mail_from=runtime_settings.get_smtp_from(),
    )


MailDep = Annotated[MailClient, Depends(get_mail)]
