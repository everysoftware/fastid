from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import AuthenticatorTransport, PublicKeyCredentialDescriptor

from fastid.auth.exceptions import NoTokenProvidedError, PasskeyVerificationError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from fastapi import Request

    from fastid.auth.models import UserPasskey
    from fastid.security.transport import Transport


class AuthBus:
    transports: Mapping[str, Transport]

    def __init__(self, *transports: Transport, auto_error: bool = True) -> None:
        self.auto_error = auto_error
        self.transports = {t.scheme_name: t for t in transports}

    def parse_request(self, request: Request, *, auto_error: bool | None = None) -> str | None:
        if auto_error is None:
            auto_error = self.auto_error
        for transport in self.transports.values():
            token = transport.get_token(request)
            if token:
                return token
        if auto_error:
            raise NoTokenProvidedError
        return None

    def __call__(self, request: Request) -> str | None:
        return self.parse_request(request)


def parse_webauthn_rp(server_url: str) -> tuple[str, str]:
    parsed = urlsplit(server_url)
    rp_id = parsed.hostname or "localhost"
    origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.scheme and parsed.netloc else server_url.rstrip("/")
    return rp_id, origin


def parse_webauthn_transports(raw: str | None) -> list[AuthenticatorTransport] | None:
    if not raw:
        return None
    valid = {member.value: member for member in AuthenticatorTransport}
    result = [valid[item] for item in raw.split(",") if item in valid]
    return result or None


def extract_transports_from_credential(credential: dict[str, Any]) -> str | None:
    response = credential.get("response")
    if not isinstance(response, dict):
        return None
    transports = response.get("transports")
    if not isinstance(transports, list):
        return None
    valid = {member.value for member in AuthenticatorTransport}
    cleaned = [str(item) for item in transports if isinstance(item, str) and item in valid]
    return ",".join(cleaned) if cleaned else None


def extract_credential_id(credential: dict[str, Any]) -> str:
    raw_id = credential.get("rawId") or credential.get("id")
    if not isinstance(raw_id, str) or not raw_id:
        raise PasskeyVerificationError
    return raw_id


def passkeys_to_descriptors(passkeys: list[UserPasskey]) -> list[PublicKeyCredentialDescriptor]:
    return [
        PublicKeyCredentialDescriptor(
            id=base64url_to_bytes(pk.credential_id),
            transports=parse_webauthn_transports(pk.transports),
        )
        for pk in passkeys
    ]
