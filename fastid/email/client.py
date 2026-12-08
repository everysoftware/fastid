import asyncio
import smtplib
from collections.abc import Callable
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from fastid.auth.schemas import Contact
from fastid.core.dependencies import log_provider

logger = log_provider.logger(__name__)


class MailClient:
    """Async wrapper around smtplib.SMTP with optional lazy connection creation."""

    def __init__(
        self,
        client: smtplib.SMTP | None = None,
        *,
        mail_from: str,
        client_factory: Callable[[], smtplib.SMTP | None] | None = None,
    ) -> None:
        self._client = client
        self._client_factory = client_factory
        self.mail_from = mail_from

    async def send(self, contact: Contact, subject: str, content: str) -> None:
        await asyncio.to_thread(self._send, contact, subject, content)

    def _send(self, contact: Contact, subject: str, content: str) -> None:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{self.mail_from}"
        msg["To"] = f"<{contact.recipient['email']}>"
        msg.attach(MIMEText(content, "html"))

        if self._client is not None:
            self._client.send_message(msg)
            return

        client = self._client_factory() if self._client_factory is not None else None
        if client is None:
            logger.warning(
                "Skipping email send to %s: SMTP is disabled or host is not configured",
                contact.recipient["email"],
            )
            return
        with client:
            client.send_message(msg)
