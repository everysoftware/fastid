from collections.abc import Callable

from aiogram import Bot

from fastid.auth.schemas import Contact
from fastid.core.dependencies import log_provider

logger = log_provider.logger(__name__)


class TelegramNotificationClient:
    """Async Telegram notification sender with optional lazy Bot creation."""

    def __init__(
        self,
        bot: Bot | None = None,
        *,
        bot_factory: Callable[[], Bot | None] | None = None,
    ) -> None:
        self._bot = bot
        self._bot_factory = bot_factory

    async def send(self, contact: Contact, content: str) -> None:
        bot = self._bot if self._bot is not None else (self._bot_factory() if self._bot_factory is not None else None)
        if bot is None:
            logger.warning(
                "Skipping Telegram send to %s: Telegram notifications are disabled or token is missing",
                contact.recipient["telegram_id"],
            )
            return
        async with bot:
            await bot.send_message(contact.recipient["telegram_id"], content)
