from collections.abc import Mapping
from typing import TYPE_CHECKING, Any
from urllib.parse import urlsplit

from fastapi import BackgroundTasks, Request
from starlette.responses import JSONResponse
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.structs import AuthenticatorTransport, PublicKeyCredentialDescriptor

from fastid.apps.schemas import AppDTO, ClientSnapshot
from fastid.auth.exceptions import NoPermissionError, NoTokenProvidedError, PasskeyVerificationError
from fastid.auth.schemas import (
    AuthorizationResponse,
    PayloadResponse,
    SubscriberType,
    TokenResponse,
    UserDTO,
)
from fastid.security.schemas import JWTPayload, TokenBundle
from fastid.security.transport import Transport
from fastid.settings.exceptions import AuthFeatureDisabledError
from fastid.webhooks.models import WebhookType
from fastid.webhooks.schemas import SendWebhookRequest

if TYPE_CHECKING:
    from fastid.auth.models import User, UserPasskey
    from fastid.webhooks.use_cases import WebhookUseCases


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


def check_user_scope(user: "User", scope: str) -> None:
    if "admin" in scope and not user.is_superuser:
        raise NoPermissionError


def build_payload_response(bundle: TokenBundle) -> PayloadResponse:
    return PayloadResponse(
        access_token=bundle.access.claims,
        id_token=bundle.id_token.claims if bundle.id_token is not None else None,
        refresh_token=bundle.refresh.claims if bundle.refresh is not None else None,
    )


def build_token_response(bundle: TokenBundle) -> TokenResponse:
    return TokenResponse(
        token_id=bundle.token_id,
        expires_in=bundle.access.expires_in,
        scope=bundle.scope,
        access_token=bundle.access.token,
        id_token=bundle.id_token.token if bundle.id_token is not None else None,
        refresh_token=bundle.refresh.token if bundle.refresh is not None else None,
    )


def build_user_auth_response(
    user: "User",
    bundle: TokenBundle,
    scope: str,
    *,
    oauth_client_id: str | None = None,
) -> AuthorizationResponse:
    user_dto = UserDTO.model_validate(user)
    if oauth_client_id is not None:
        fields = {"id", "created_at", "updated_at"}
        scopes = scope.split()
        if "email" in scopes:
            fields.update({"email", "is_verified"})
        if "name" in scopes:
            fields.update({"first_name", "last_name"})
        user_dto = UserDTO.model_validate(user_dto.model_dump(include=fields))
    return AuthorizationResponse(
        user=user_dto,
        payload=build_payload_response(bundle),
        token=build_token_response(bundle),
    )


def build_app_auth_response(app: ClientSnapshot, bundle: TokenBundle) -> AuthorizationResponse:
    return AuthorizationResponse(
        app=AppDTO.model_validate(app),
        payload=build_payload_response(bundle),
        token=build_token_response(bundle),
        sub_type=SubscriberType.app,
    )


def build_userinfo_response(user: "User", payload: JWTPayload) -> Any:
    if payload.oauth_client_id is None:
        return user
    fields = {"id"}
    if "name" in payload.scopes:
        fields.update({"first_name", "last_name"})
    if "email" in payload.scopes:
        fields.update({"email", "is_verified"})
    body: dict[str, Any] = {
        "sub": str(user.id),
        **UserDTO.model_validate(user).model_dump(mode="json", include=fields),
    }
    if payload.roles:
        body["roles"] = payload.roles
    if payload.permissions:
        body["permissions"] = payload.permissions
    return JSONResponse(body)


def require_auth_feature(enabled: bool, message: str) -> None:  # noqa: FBT001
    if not enabled:
        raise AuthFeatureDisabledError(message)


def schedule_login_webhook(background: BackgroundTasks, webhooks: "WebhookUseCases", user: UserDTO) -> None:
    webhook = SendWebhookRequest(type=WebhookType.user_login, payload={"user": user.model_dump(mode="json")})
    background.add_task(webhooks.send, webhook)  # pragma: nocover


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
