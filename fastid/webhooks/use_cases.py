from typing import Any

from fastid.cache.dependencies import CacheDep
from fastid.cache.exceptions import KeyNotFoundError
from fastid.core.base import UseCase
from fastid.database.dependencies import UOWRawDep
from fastid.database.uow import SQLAlchemyUOW
from fastid.security.webhooks import (
    generate_headers,
    get_event_id,
    get_timestamp,
    get_webhook_id,
)
from fastid.settings.utils import runtime_settings
from fastid.webhooks.models import Webhook, WebhookEvent, WebhookType
from fastid.webhooks.repositories import WebhookTypeSpecification
from fastid.webhooks.schemas import Event, SendWebhookRequest, WebhookPayload
from fastid.webhooks.senders.dependencies import SenderDep


class WebhookUseCases(UseCase):
    def __init__(self, uow: UOWRawDep, cache: CacheDep, sender: SenderDep) -> None:
        self.uow = SQLAlchemyUOW(uow.session_factory)
        self.cache = cache
        self.sender = sender

    async def send(self, dto: SendWebhookRequest) -> None:
        webhooks = await self._load_webhooks(dto.type)
        payload = self._build_payload(dto)
        for webhook in webhooks:
            await self._deliver_webhook(webhook, payload)

    async def _load_webhooks(self, webhook_type: WebhookType) -> list[Webhook]:
        cache_key = f"webhooks:{webhook_type}"
        try:
            cached = await self.cache.get(cache_key)
        except KeyNotFoundError:
            async with self.uow:
                webhook_page = await self.uow.webhooks.get_many(WebhookTypeSpecification(webhook_type))
                webhooks = list(webhook_page.items)
            await self.cache.set(
                cache_key,
                [{"id": str(w.id), "secret": w.secret, "url": w.url} for w in webhooks],
                expire=runtime_settings.get_int("webhooks.page_expires_in_seconds"),
            )
            return webhooks
        return [Webhook(**w) for w in cached]

    @staticmethod
    def _build_payload(dto: SendWebhookRequest) -> dict[str, Any]:
        event_dto = Event(event_type=dto.type, event_id=get_event_id(), timestamp=get_timestamp())
        return WebhookPayload(event=event_dto, data=dto.payload).model_dump(mode="json")

    async def _deliver_webhook(self, webhook: Webhook, payload: dict[str, Any]) -> None:
        webhook_id = get_webhook_id()
        timestamp = get_timestamp()
        headers = generate_headers(payload, timestamp, str(webhook_id), webhook.secret)
        request = {"headers": headers, "body": payload}
        data = await self.sender.send(webhook.url, payload, headers)
        event = WebhookEvent(
            id=webhook_id,
            webhook_id=webhook.id,
            request=request,
            status_code=data["status_code"],
            response=data["content"],
        )
        async with self.uow:
            await self.uow.webhook_events.add(event)
