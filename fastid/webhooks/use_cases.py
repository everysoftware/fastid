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
from fastid.webhooks.models import Webhook, WebhookEvent
from fastid.webhooks.repositories import WebhookTypeSpecification
from fastid.webhooks.schemas import Event, SendWebhookRequest, WebhookPayload
from fastid.webhooks.senders.dependencies import SenderDep


class WebhookUseCases(UseCase):
    def __init__(self, uow: UOWRawDep, cache: CacheDep, sender: SenderDep) -> None:
        self.uow = SQLAlchemyUOW(uow.session_factory)
        self.cache = cache
        self.sender = sender

    async def send(self, dto: SendWebhookRequest) -> None:
        cache_key = f"webhooks:{dto.type}"
        try:
            cached = await self.cache.get(cache_key)
        except KeyNotFoundError:
            async with self.uow:
                webhook_page = await self.uow.webhooks.get_many(WebhookTypeSpecification(dto.type))
                webhooks = webhook_page.items
            await self.cache.set(
                cache_key,
                [{"id": str(w.id), "secret": w.secret, "url": w.url} for w in webhooks],
                expire=runtime_settings.get_int("webhooks.page_expires_in_seconds"),
            )
        else:
            webhooks = [Webhook(**w) for w in cached]
        event_id = get_event_id()
        event_timestamp = get_timestamp()
        event_dto = Event(event_type=dto.type, event_id=event_id, timestamp=event_timestamp)
        payload = WebhookPayload(event=event_dto, data=dto.payload).model_dump(mode="json")
        for webhook in webhooks:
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
