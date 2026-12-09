from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from fastid.integrations.exceptions import DiscoveryError
from fastid.oauth.exceptions import OAuthProviderValidationError
from fastid.oauth.utils import validate_provider_url
from fastid.security.crypto import generate_random_state
from fastid.security.pkce import generate_pkce_challenge, generate_pkce_verifier

__all__ = [
    "apply_field_mapping",
    "clean_str",
    "extract_dot_path",
    "generate_pkce_challenge",
    "generate_pkce_verifier",
    "generate_random_state",
    "validate_safe_url",
]


def clean_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def validate_safe_url(raw: str | None, *, field_label: str) -> str | None:
    try:
        return validate_provider_url(raw, field_label=field_label)
    except OAuthProviderValidationError as e:
        raise DiscoveryError(str(e)) from e


def extract_dot_path(payload: Mapping[str, Any], path: str) -> Any:
    """Resolve a dot-separated path (e.g. ``user.profile.email``) inside nested dicts."""
    current: Any = payload
    for segment in path.split("."):
        if not isinstance(current, Mapping) or segment not in current:
            return None
        current = current[segment]
    return current


def apply_field_mapping(
    payload: Mapping[str, Any],
    mapping: Mapping[str, str] | None,
) -> dict[str, Any]:
    """Return a copy of payload with custom dot-path mappings projected onto target keys."""
    result = dict(payload)
    if not mapping:
        return result
    for target_key, source_path in mapping.items():
        if not target_key or not source_path:
            continue
        value = extract_dot_path(payload, source_path)
        if value is not None:
            result[target_key] = value
    return result
