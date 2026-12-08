from typing import Any
from urllib.parse import urlsplit

import httpx

from fastid.settings.utils import runtime_settings

HTTP_SERVER_ERROR_MIN = 500


class WebhookSender:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def send(self, url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        scheme = urlsplit(url).scheme.lower()
        if scheme == "http" and not runtime_settings.get_bool("webhooks.allow_insecure_urls"):
            return {"status_code": 0, "content": {"error": "Insecure HTTP webhook URLs are disabled"}}

        timeout = float(runtime_settings.get_int("webhooks.timeout_seconds"))
        max_retries = runtime_settings.get_int("webhooks.max_retries")
        attempts = max(1, max_retries + 1)

        last_error: str | None = None
        response: httpx.Response | None = None
        for _ in range(attempts):
            try:
                response = await self.client.post(url, json=payload, headers=headers, timeout=timeout)
            except httpx.RequestError as e:
                last_error = str(e)
                continue
            if response.status_code < HTTP_SERVER_ERROR_MIN:
                break

        if response is None:
            return {"status_code": 0, "content": {"error": last_error or "Webhook delivery failed"}}
        try:
            content = response.json()
        except Exception:  # noqa: BLE001
            content = {"text": response.text}
        return {"status_code": response.status_code, "content": content}
