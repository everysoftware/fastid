import pytest

from fastid.integrations.custom.oauth import GenericOIDCClient
from fastid.integrations.schemas import OIDCUserinfoClaims
from fastid.integrations.utils import apply_field_mapping, extract_dot_path
from fastid.oauth.exceptions import OAuthProviderValidationError
from fastid.oauth.schemas import CustomOAuthProviderPayload
from fastid.oauth.utils import parse_mapping_json, validate_custom_provider_fields


def test_extract_dot_path_and_apply_mapping() -> None:
    payload = {
        "data": {
            "user": {"uid": "u-42", "contact": {"mail": "jane@example.com"}},
            "access_token": "tok-123",
        }
    }
    assert extract_dot_path(payload, "data.user.uid") == "u-42"
    assert extract_dot_path(payload, "data.missing.path") is None

    mapped = apply_field_mapping(payload, {"sub": "data.user.uid", "email": "data.user.contact.mail"})
    assert mapped["sub"] == "u-42"
    assert mapped["email"] == "jane@example.com"


async def test_generic_oidc_client_applies_token_and_userinfo_mappings() -> None:
    client = GenericOIDCClient(
        name="corp",
        title="Corp SSO",
        client_id="cid",
        client_secret="csec",  # noqa: S106  # pragma: allowlist secret
        authorization_url="https://sso.example.com/auth",
        token_url="https://sso.example.com/token",  # noqa: S106
        userinfo_url="https://sso.example.com/me",
        token_mapping={"access_token": "result.token", "token_type": "result.kind"},
        userinfo_mapping={
            "sub": "account.id",
            "email": "account.email",
            "given_name": "profile.first",
            "family_name": "profile.last",
            "picture": "profile.avatar.url",
        },
    )
    token = await client.convert_token({"result": {"token": "abc-123", "kind": "Bearer"}})
    assert token.access_token == "abc-123"  # noqa: S105
    assert token.token_type == "Bearer"  # noqa: S105

    openid = await client.convert_userinfo(
        {
            "account": {"id": 99, "email": "alice@example.com"},
            "profile": {"first": "Alice", "last": "Smith", "avatar": {"url": "https://cdn.example.com/a.png"}},
        }
    )
    assert openid.id == "99"
    assert openid.email == "alice@example.com"
    assert openid.first_name == "Alice"
    assert openid.last_name == "Smith"
    assert openid.picture == "https://cdn.example.com/a.png"


def test_oidc_userinfo_claims_pydantic_parsing() -> None:
    claims = OIDCUserinfoClaims.model_validate(
        {"user_id": 777, "login": "jdoe", "email_verified": "true", "avatar_url": "https://cdn.example.com/x.jpg"}
    )
    openid = claims.to_open_id(fallback_prefix="Custom")
    assert openid.id == "777"
    assert openid.first_name == "jdoe"
    assert openid.email_verified is True
    assert openid.picture == "https://cdn.example.com/x.jpg"


def test_parse_and_validate_custom_mappings() -> None:
    parsed = parse_mapping_json('{"email": "user.email"}', field_label="Userinfo mapping")
    assert parsed == {"email": "user.email"}

    with pytest.raises(OAuthProviderValidationError):
        parse_mapping_json("{not-json", field_label="Userinfo mapping")

    with pytest.raises(OAuthProviderValidationError):
        validate_custom_provider_fields(
            CustomOAuthProviderPayload(
                name="acme",
                display_name="Acme",
                client_id="cid",
                issuer_url="https://sso.example.com",
                userinfo_mapping={"unsupported_key": "a.b"},
            )
        )
