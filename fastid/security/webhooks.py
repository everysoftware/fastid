import hashlib
import hmac
import json
import time
from typing import Any
from uuid import UUID

from fastid.database.utils import new_id
from fastid.settings.utils import runtime_settings
from fastid.webhooks.schemas import SignatureAlgorithm

HASH_FUNCTIONS = {
    SignatureAlgorithm.sha256: hashlib.sha256,
    SignatureAlgorithm.sha512: hashlib.sha512,
    SignatureAlgorithm.sha1: hashlib.sha1,
}


def _resolve_signature_algorithm(algorithm: SignatureAlgorithm | None) -> SignatureAlgorithm:
    if algorithm is not None:
        return algorithm
    return SignatureAlgorithm(runtime_settings.get_str("webhooks.signature_algorithm"))


def generate_headers(
    payload: dict[str, Any],
    timestamp: int,
    webhook_id: str,
    secret_key: str,
    *,
    algorithm: SignatureAlgorithm | None = None,
) -> dict[str, str]:
    signature = generate_signature(payload, webhook_id, timestamp, secret_key, algorithm=algorithm)
    return {
        runtime_settings.get_str("webhooks.id_header"): webhook_id,
        runtime_settings.get_str("webhooks.timestamp_header"): str(timestamp),
        runtime_settings.get_str("webhooks.signature_header"): signature,
    }


def generate_signature(
    payload: dict[str, Any],
    webhook_id: str,
    timestamp: int,
    secret_key: str,
    *,
    algorithm: SignatureAlgorithm | None = None,
) -> str:
    payload_str = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    payload_str = f"{webhook_id}.{timestamp}.{payload_str}"
    hash_func = HASH_FUNCTIONS[_resolve_signature_algorithm(algorithm)]
    hmac_obj = hmac.new(key=secret_key.encode(), msg=payload_str.encode(), digestmod=hash_func)
    return hmac_obj.hexdigest()


def verify_headers(
    payload: dict[str, Any],
    headers: dict[str, str],
    secret_key: str,
    tolerance_seconds: int | None = None,
) -> bool:
    resolved_tolerance = (
        tolerance_seconds if tolerance_seconds is not None else runtime_settings.get_int("webhooks.tolerance_seconds")
    )
    try:
        timestamp = int(headers[runtime_settings.get_str("webhooks.timestamp_header")])
        webhook_id = headers[runtime_settings.get_str("webhooks.id_header")]
        received_signature = headers[runtime_settings.get_str("webhooks.signature_header")]
    except (KeyError, ValueError):  # pragma: nocover
        return False

    if not all([timestamp, webhook_id, received_signature]):
        return False

    if not is_timestamp_valid(timestamp, resolved_tolerance):
        return False

    expected_signature = generate_signature(payload, webhook_id, timestamp, secret_key)
    return hmac.compare_digest(received_signature, expected_signature)


def get_event_id() -> UUID:
    return new_id()


def get_webhook_id() -> UUID:
    return new_id()


def get_timestamp() -> int:
    return int(time.time())


def is_timestamp_valid(timestamp: int, tolerance_seconds: int) -> bool:
    current_time = int(time.time())
    return abs(current_time - timestamp) <= tolerance_seconds
