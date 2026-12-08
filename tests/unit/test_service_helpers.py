import base64
import hashlib
import json

import pytest

from fastid.apps.exceptions import InvalidAuthorizationCodeError
from fastid.auth.exceptions import InvalidConsentError
from fastid.auth.models import User
from fastid.auth.utils import validate_pkce_challenge, verify_pkce_verifier
from fastid.notify.exceptions import WrongCodeError
from fastid.notify.schemas import UserAction
from fastid.notify.utils import resolve_valid_verify_contacts, verify_stored_otp
from fastid.oauth.exceptions import OAuthProviderValidationError
from fastid.oauth.schemas import CustomOAuthProviderPayload
from fastid.oauth.utils import validate_custom_provider_fields
from fastid.settings.schemas import SettingGroup
from fastid.settings.utils import collect_group_setting_updates


def _make_s256_challenge(verifier: str) -> str:
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def test_validate_pkce_challenge_accepts_valid_s256_and_none() -> None:
    verifier = "a" * 43
    challenge = _make_s256_challenge(verifier)
    validate_pkce_challenge(None, None)
    validate_pkce_challenge(challenge, "S256")


@pytest.mark.parametrize(
    ("challenge", "method"),
    [
        ("short", "S256"),
        ("a" * 43, "plain"),
        ("a" * 43, None),
        (None, "S256"),
    ],
)
def test_validate_pkce_challenge_rejects_invalid_inputs(challenge: str | None, method: str | None) -> None:
    with pytest.raises(InvalidConsentError):
        validate_pkce_challenge(challenge, method)


def test_verify_pkce_verifier_succeeds_and_rejects_mismatches() -> None:
    verifier = "valid_verifier_" + ("x" * 30)
    challenge = _make_s256_challenge(verifier)

    verify_pkce_verifier(None, "")
    verify_pkce_verifier(challenge, verifier)

    with pytest.raises(InvalidAuthorizationCodeError):
        verify_pkce_verifier(None, verifier)
    with pytest.raises(InvalidAuthorizationCodeError):
        verify_pkce_verifier(challenge, "too-short")
    with pytest.raises(InvalidAuthorizationCodeError):
        verify_pkce_verifier(challenge, "b" * 43)


def test_resolve_valid_verify_contacts_variants() -> None:
    user = User(email="Current@Example.COM", telegram_id=42)
    assert resolve_valid_verify_contacts(user) == {"current@example.com"}
    assert resolve_valid_verify_contacts(user, expected_contact=" New@Example.com ") == {"new@example.com"}
    assert resolve_valid_verify_contacts(
        user,
        expected_contact=" New@Example.com ",
        allow_current_contact=True,
    ) == {"new@example.com", "current@example.com"}


def test_verify_stored_otp_json_and_legacy() -> None:
    verify_stored_otp("123456", "123456")
    with pytest.raises(WrongCodeError):
        verify_stored_otp("123456", "000000")

    payload = json.dumps({"code": "654321", "action": str(UserAction.change_email), "contact": "user@example.com"})
    verify_stored_otp(payload, "654321", expected_action=UserAction.change_email, expected_contact=" User@Example.com ")

    with pytest.raises(WrongCodeError):
        verify_stored_otp("{bad-json", "654321")
    with pytest.raises(WrongCodeError):
        verify_stored_otp(payload, "654321", expected_action=UserAction.recover_password)
    with pytest.raises(WrongCodeError):
        verify_stored_otp(payload, "654321", expected_contact="other@example.com")


def test_collect_group_setting_updates_filters_env_and_empty_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FASTID_BRANDING_TITLE", raising=False)
    monkeypatch.setenv("FASTID_BRANDING_NOTIFY_FROM", "locked")
    updates = collect_group_setting_updates(
        SettingGroup.appearance,
        {
            "branding.title": "  FastID Custom  ",
            "branding.notify_from": "ignored",
            "unrelated.key": "ignored",
        },
    )
    assert updates == [("branding.title", "FastID Custom", False)]

    monkeypatch.delenv("FASTID_SMTP_PASSWORD", raising=False)
    secret_updates = collect_group_setting_updates(
        SettingGroup.notifications_tokens,
        {"email.smtp_password": "   "},
    )
    assert secret_updates == []


def test_validate_custom_provider_fields_normalizes_and_validates() -> None:
    payload = CustomOAuthProviderPayload(
        name="okta",
        display_name="  Okta SSO  ",
        client_id="  client-123  ",
        issuer_url="https://example.okta.com",
        scopes="openid, profile email openid",
        button_color="#ABC",
    )
    validated = validate_custom_provider_fields(payload)
    assert validated.display_name == "Okta SSO"
    assert validated.client_id == "client-123"
    assert validated.scopes == "openid profile email"
    assert validated.button_color == "#aabbcc"

    bad_payload = CustomOAuthProviderPayload(
        name="okta",
        display_name="Okta",
        client_id="client-123",
    )
    with pytest.raises(OAuthProviderValidationError):
        validate_custom_provider_fields(bad_payload)
