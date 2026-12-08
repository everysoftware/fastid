import base64
import hashlib
import re
import secrets
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from fastapi import Request
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import AuthenticatorTransport, PublicKeyCredentialDescriptor

from fastid.apps.exceptions import InvalidAuthorizationCodeError
from fastid.auth.exceptions import InvalidConsentError, NoTokenProvidedError, PasskeyVerificationError
from fastid.security.transport import Transport

if TYPE_CHECKING:
    from fastid.auth.models import UserPasskey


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


def passkeys_to_descriptors(passkeys: list["UserPasskey"]) -> list[PublicKeyCredentialDescriptor]:
    return [
        PublicKeyCredentialDescriptor(
            id=base64url_to_bytes(pk.credential_id),
            transports=parse_webauthn_transports(pk.transports),
        )
        for pk in passkeys
    ]


def validate_pkce_challenge(code_challenge: str | None, code_challenge_method: str | None) -> None:
    """Validate PKCE S256 challenge parameters on an authorization request."""
    if code_challenge is not None:
        if code_challenge_method != "S256" or not re.fullmatch(r"[A-Za-z0-9_-]{43}", code_challenge):
            raise InvalidConsentError
    elif code_challenge_method is not None:
        raise InvalidConsentError


def verify_pkce_verifier(challenge: str | None, code_verifier: str) -> None:
    """Verify an authorization-code PKCE verifier against the stored S256 challenge."""
    if not challenge:
        if code_verifier:
            raise InvalidAuthorizationCodeError
        return
    if not re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", code_verifier):
        raise InvalidAuthorizationCodeError
    actual = base64.urlsafe_b64encode(hashlib.sha256(code_verifier.encode()).digest()).rstrip(b"=").decode()
    if not secrets.compare_digest(challenge, actual):
        raise InvalidAuthorizationCodeError
