from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin

import anyio
import anyio.to_thread
import httpx
from starlette import status

from fastid.core.dependencies import log
from fastid.oauth.constants import (
    AVATAR_IMPORT_MAX_REDIRECTS,
    AVATAR_IMPORT_TIMEOUT_SECONDS,
    AVATAR_REDIRECT_STATUS_CODES,
)
from fastid.oauth.utils import is_public_ip, redact_url_for_log, validate_avatar_url
from fastid.profile.avatars import ALLOWED_AVATAR_CONTENT_TYPES, MAX_UPLOAD, process_avatar_image


async def _ensure_public_dns_target(host: str, port: int) -> None:
    """Resolve hostname and ensure every returned address is publicly routable."""
    normalized = host.rstrip(".").lower()
    try:
        ipaddress.ip_address(normalized)
    except ValueError:
        pass
    else:
        return

    infos = await anyio.to_thread.run_sync(socket.getaddrinfo, normalized, port, 0, socket.SOCK_STREAM)
    if not infos:
        msg = "Avatar host DNS resolution returned no addresses."
        raise ValueError(msg)

    for info in infos:
        raw_addr = str(info[4][0]).split("%", 1)[0]
        ip = ipaddress.ip_address(raw_addr)
        if not is_public_ip(ip):
            msg = "Avatar host resolved to a non-public IP address."
            raise ValueError(msg)


class SafeAvatarHTTPTransport(httpx.AsyncHTTPTransport):
    """HTTP transport that validates HTTPS URLs and resolved IPs before opening a connection."""

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        validate_avatar_url(str(request.url))
        host = request.url.host
        port = request.url.port or 443
        await _ensure_public_dns_target(host, port)
        return await super().handle_async_request(request)


class OAuthAvatarService:
    """Best-effort downloader and normalizer for OAuth provider profile pictures."""

    def __init__(
        self,
        http_client: httpx.AsyncClient | None = None,
        *,
        timeout: float = AVATAR_IMPORT_TIMEOUT_SECONDS,
        max_redirects: int = AVATAR_IMPORT_MAX_REDIRECTS,
    ) -> None:
        self.http_client = http_client
        self.timeout = timeout
        self.max_redirects = max_redirects

    async def import_from_url(self, picture_url: str | None) -> bytes | None:
        """Download, validate, and normalize an OAuth avatar URL; return None on any failure."""
        if picture_url is None or not picture_url.strip():
            return None
        try:
            return await self._download_and_process(picture_url)
        except Exception as exc:  # noqa: BLE001 - avatar import must never break authentication
            log.warning("Failed to import OAuth avatar from %s: %s", redact_url_for_log(picture_url), exc)
            return None

    async def _download_and_process(self, picture_url: str) -> bytes:
        initial_url = validate_avatar_url(picture_url)
        with anyio.fail_after(self.timeout):
            if self.http_client is not None:
                raw_bytes = await self._fetch_bytes(self.http_client, initial_url)
            else:
                async with httpx.AsyncClient(
                    transport=SafeAvatarHTTPTransport(),
                    follow_redirects=False,
                    timeout=self.timeout,
                ) as client:
                    raw_bytes = await self._fetch_bytes(client, initial_url)
        return await anyio.to_thread.run_sync(process_avatar_image, raw_bytes)

    async def _fetch_bytes(self, client: httpx.AsyncClient, url: str) -> bytes:
        current_url = url
        for _ in range(self.max_redirects + 1):
            current_url = validate_avatar_url(current_url)
            async with client.stream("GET", current_url, follow_redirects=False, timeout=self.timeout) as response:
                if response.status_code in AVATAR_REDIRECT_STATUS_CODES:
                    location = response.headers.get("location")
                    if not location:
                        msg = "Avatar redirect response is missing Location header."
                        raise ValueError(msg)
                    current_url = validate_avatar_url(urljoin(current_url, location))
                    continue

                if response.status_code != status.HTTP_200_OK:
                    msg = f"Avatar server returned HTTP {response.status_code}."
                    raise ValueError(msg)

                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                if content_type not in ALLOWED_AVATAR_CONTENT_TYPES:
                    msg = f"Unsupported avatar content-type: {content_type or '<missing>'}."
                    raise ValueError(msg)

                raw_length = response.headers.get("content-length")
                if raw_length is not None:
                    try:
                        content_length = int(raw_length)
                    except ValueError as exc:
                        msg = "Invalid avatar Content-Length header."
                        raise ValueError(msg) from exc
                    if content_length < 0 or content_length > MAX_UPLOAD:
                        msg = f"Avatar exceeds maximum size ({MAX_UPLOAD} bytes)."
                        raise ValueError(msg)

                data = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(data) + len(chunk) > MAX_UPLOAD:
                        msg = f"Avatar exceeds maximum size ({MAX_UPLOAD} bytes)."
                        raise ValueError(msg)
                    data.extend(chunk)

                if not data:
                    msg = "Avatar response body is empty."
                    raise ValueError(msg)
                return bytes(data)

        msg = "Exceeded maximum redirects while fetching avatar."
        raise ValueError(msg)
