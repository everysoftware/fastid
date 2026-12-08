from __future__ import annotations

import socket
from io import BytesIO
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock

import anyio
import httpx
import pytest
from PIL import Image

from fastid.core.dependencies import log
from fastid.oauth.avatar_service import OAuthAvatarService, SafeAvatarHTTPTransport
from fastid.oauth.utils import redact_url_for_log, validate_avatar_url
from fastid.profile.avatars import AVATAR_SIZE, MAX_UPLOAD

if TYPE_CHECKING:
    from collections.abc import AsyncIterator


def _make_image_bytes(
    image_format: str,
    size: tuple[int, int] = (320, 240),
    *,
    color: str = "blue",
    exif: bool = False,
) -> bytes:
    image = Image.new("RGB", size, color)
    out = BytesIO()
    if exif and image_format == "JPEG":
        exif_obj = image.getexif()
        exif_obj[0x010E] = "Camera description"
        image.save(out, image_format, exif=exif_obj)
    else:
        image.save(out, image_format)
    return out.getvalue()


def _make_animated_webp_bytes() -> bytes:
    frames = [Image.new("RGB", (32, 32), "red"), Image.new("RGB", (32, 32), "green")]
    out = BytesIO()
    frames[0].save(out, "WEBP", save_all=True, append_images=frames[1:], duration=100, loop=0)
    return out.getvalue()


@pytest.mark.parametrize(
    ("image_format", "content_type"),
    [
        ("PNG", "image/png"),
        ("JPEG", "image/jpeg; charset=utf-8"),
        ("WEBP", "IMAGE/WEBP"),
    ],
)
async def test_import_valid_avatar_formats(image_format: str, content_type: str) -> None:
    payload = _make_image_bytes(image_format, size=(640, 480), exif=(image_format == "JPEG"))
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(200, content=payload, headers={"Content-Type": content_type})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OAuthAvatarService(http_client=client)
        result = await service.import_from_url("https://cdn.example.com/avatars/user.img")

    assert requested_urls == ["https://cdn.example.com/avatars/user.img"]
    assert result is not None
    with Image.open(BytesIO(result)) as stored:
        assert stored.format == "WEBP"
        assert stored.size == AVATAR_SIZE
        assert not stored.getexif()


async def test_import_follows_safe_redirects_and_rejects_loop() -> None:
    payload = _make_image_bytes("PNG")
    calls = 0

    def redirect_ok(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if str(request.url) == "https://cdn.example.com/start":
            return httpx.Response(302, headers={"Location": "https://images.example.org/final.png"})
        return httpx.Response(200, content=payload, headers={"Content-Type": "image/png"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(redirect_ok)) as client:
        service = OAuthAvatarService(http_client=client, max_redirects=2)
        result = await service.import_from_url("https://cdn.example.com/start")
    expected_calls = 2
    assert result is not None
    assert calls == expected_calls

    def redirect_loop(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://cdn.example.com/loop"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(redirect_loop)) as client:
        service = OAuthAvatarService(http_client=client, max_redirects=2)
        assert await service.import_from_url("https://cdn.example.com/loop") is None


@pytest.mark.parametrize(
    "bad_redirect_target",
    [
        "http://cdn.example.com/insecure.png",
        "https://127.0.0.1/secret.png",
        "https://169.254.169.254/latest/meta-data/",
        "https://localhost/internal.png",
        "file:///etc/passwd",
    ],
)
async def test_import_rejects_unsafe_redirect_target(bad_redirect_target: str) -> None:
    requested_urls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested_urls.append(str(request.url))
        return httpx.Response(302, headers={"Location": bad_redirect_target})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OAuthAvatarService(http_client=client)
        result = await service.import_from_url("https://cdn.example.com/avatar")

    assert result is None
    assert requested_urls == ["https://cdn.example.com/avatar"]


@pytest.mark.parametrize(
    "unsafe_url",
    [
        "",
        "   ",
        "http://cdn.example.com/avatar.png",
        "ftp://cdn.example.com/avatar.png",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "data:image/png;base64,AAAA",
        "/relative/avatar.png",
        "//cdn.example.com/avatar.png",
        "https://user:pass@cdn.example.com/avatar.png",  # pragma: allowlist secret
        "https://cdn.example.com/avatar.png#frag",
        "https://cdn.example.com/avatar with space.png",
        "https://cdn.example.com\\avatar.png",
        "https://localhost/avatar.png",
        "https://sub.localhost/avatar.png",
        "https://service.local/avatar.png",
        "https://metadata.google.internal/computeMetadata/v1/",
        "https://internal-service/avatar.png",
        "https://2130706433/avatar.png",
        "https://0x7f000001/avatar.png",
        "https://127.0.0.1/avatar.png",
        "https://10.0.0.5/avatar.png",
        "https://172.16.0.1/avatar.png",
        "https://192.168.1.10/avatar.png",
        "https://169.254.169.254/latest/meta-data/",
        "https://100.64.0.1/avatar.png",
        "https://0.0.0.0/avatar.png",
        "https://[::1]/avatar.png",
        "https://[fe80::1]/avatar.png",
        "https://[fc00::1]/avatar.png",
        "https://[::ffff:127.0.0.1]/avatar.png",
        "https://[::ffff:169.254.169.254]/avatar.png",
    ],
)
async def test_validate_and_reject_unsafe_urls(unsafe_url: str) -> None:
    with pytest.raises(ValueError, match="."):
        validate_avatar_url(unsafe_url)

    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OAuthAvatarService(http_client=client)
        assert await service.import_from_url(unsafe_url) is None
    assert not called


@pytest.mark.parametrize(
    "valid_url",
    [
        "https://lh3.googleusercontent.com/a/ACg8ocK123",
        "https://avatars.yandex.net/get-yapic/12345/islands-200",
        "https://t.me/i/userpic/320/durov.jpg",
        "https://93.184.216.34/avatar.png",
        "https://[2001:4860:4860::8888]/avatar.png",
    ],
)
def test_validate_allows_public_https_urls(valid_url: str) -> None:
    assert validate_avatar_url(valid_url) == valid_url


@pytest.mark.parametrize("resolved_ip", ["127.0.0.1", "169.254.169.254", "10.0.0.1", "::1"])
async def test_safe_transport_rejects_dns_resolving_to_non_public_ip(
    monkeypatch: pytest.MonkeyPatch,
    resolved_ip: str,
) -> None:
    def fake_getaddrinfo(host: str, port: Any, family: int = 0, type_: int = 0) -> list[Any]:
        sock_family = socket.AF_INET6 if ":" in resolved_ip else socket.AF_INET
        return [(sock_family, socket.SOCK_STREAM, 6, "", (resolved_ip, 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)
    super_send = AsyncMock()
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", super_send)

    transport = SafeAvatarHTTPTransport()
    request = httpx.Request("GET", "https://rebind.example.com/avatar.png")
    with pytest.raises(ValueError, match="non-public"):
        await transport.handle_async_request(request)
    super_send.assert_not_awaited()


async def test_import_rejects_oversized_content_length() -> None:
    class _ForbiddenBodyStream(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            msg = "Body stream must not be read when Content-Length exceeds limit"
            raise AssertionError(msg)
            yield b""

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"Content-Type": "image/png", "Content-Length": str(MAX_UPLOAD + 1)},
            stream=_ForbiddenBodyStream(),
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OAuthAvatarService(http_client=client)
        assert await service.import_from_url("https://cdn.example.com/huge.png") is None


async def test_import_rejects_oversized_streaming_response() -> None:
    class _HugeStream(httpx.AsyncByteStream):
        async def __aiter__(self) -> AsyncIterator[bytes]:
            chunk = b"x" * (1024 * 1024)
            for _ in range(6):
                yield chunk

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"Content-Type": "image/png"}, stream=_HugeStream())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OAuthAvatarService(http_client=client)
        assert await service.import_from_url("https://cdn.example.com/stream-huge.png") is None


@pytest.mark.parametrize(
    ("content_type", "body"),
    [
        ("image/svg+xml", b"<svg></svg>"),
        ("text/html", b"<html>not an image</html>"),
        ("", _make_image_bytes("PNG")),
        ("image/png", b"not an image"),
        ("image/png", b""),
        ("image/webp", _make_animated_webp_bytes()),
    ],
)
async def test_import_rejects_invalid_content_type_or_bytes(content_type: str, body: bytes) -> None:
    headers = {"Content-Type": content_type} if content_type else {}

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers=headers)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OAuthAvatarService(http_client=client)
        assert await service.import_from_url("https://cdn.example.com/bad-avatar") is None


async def test_import_handles_http_errors_and_timeouts_gracefully(monkeypatch: pytest.MonkeyPatch) -> None:
    warning_mock = MagicMock()
    monkeypatch.setattr(log, "warning", warning_mock)

    def not_found(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(not_found)) as client:
        service = OAuthAvatarService(http_client=client)
        assert await service.import_from_url("https://cdn.example.com/missing.png?token=secret-value") is None

    warning_mock.assert_called_once()
    rendered_warning = warning_mock.call_args.args[0] % warning_mock.call_args.args[1:]
    assert "https://cdn.example.com/missing.png" in rendered_warning
    assert "secret-value" not in rendered_warning

    def timeout_handler(request: httpx.Request) -> httpx.Response:
        msg = "timed out"
        raise httpx.ReadTimeout(msg, request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(timeout_handler)) as client:
        service = OAuthAvatarService(http_client=client)
        assert await service.import_from_url("https://cdn.example.com/slow.png") is None

    async def slow_handler(_request: httpx.Request) -> httpx.Response:
        await anyio.sleep(0.2)
        return httpx.Response(200, content=_make_image_bytes("PNG"), headers={"Content-Type": "image/png"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(slow_handler)) as client:
        service = OAuthAvatarService(http_client=client, timeout=0.05)
        assert await service.import_from_url("https://cdn.example.com/very-slow.png") is None


async def test_import_skips_none_or_blank_url() -> None:
    called = False

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        service = OAuthAvatarService(http_client=client)
        assert await service.import_from_url(None) is None
        assert await service.import_from_url("   ") is None
    assert not called


def test_redact_url_for_log_strips_query_and_fragment() -> None:
    assert (
        redact_url_for_log("https://cdn.example.com/u/avatar.png?sig=secret#frag")
        == "https://cdn.example.com/u/avatar.png"
    )
    assert redact_url_for_log("not a url") == "<invalid-url>"
