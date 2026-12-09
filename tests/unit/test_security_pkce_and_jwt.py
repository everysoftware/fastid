import datetime

import pytest

from fastid.database.utils import new_id
from fastid.security.crypto import constant_time_compare, generate_random_state, generate_secret_token, sha256_hex
from fastid.security.exceptions import InvalidPKCEChallengeError, InvalidPKCEVerifierError, InvalidTokenTypeError
from fastid.security.jwt import jwt_backend
from fastid.security.pkce import (
    generate_pkce_challenge,
    generate_pkce_verifier,
    validate_pkce_challenge,
    verify_pkce_verifier,
)
from fastid.security.schemas import TokenType, UserTokenClaims, VerifyTokenClaims

MIN_TOKEN_LEN = 16


def test_pkce_roundtrip_and_validation() -> None:
    verifier = generate_pkce_verifier("state-123", "secret-key")
    challenge = generate_pkce_challenge(verifier)

    validate_pkce_challenge(challenge, "S256")
    verify_pkce_verifier(challenge, verifier)

    with pytest.raises(InvalidPKCEChallengeError):
        validate_pkce_challenge(challenge, "plain")

    with pytest.raises(InvalidPKCEChallengeError):
        validate_pkce_challenge(None, "S256")

    with pytest.raises(InvalidPKCEVerifierError):
        verify_pkce_verifier(challenge, "x" * 43)

    with pytest.raises(InvalidPKCEVerifierError):
        verify_pkce_verifier(None, verifier)


def test_crypto_helpers() -> None:
    token = generate_secret_token(24)
    state = generate_random_state(48)
    assert len(token) > MIN_TOKEN_LEN
    assert len(state) > MIN_TOKEN_LEN
    digest = sha256_hex("hello")
    assert constant_time_compare(digest, sha256_hex("hello"))
    assert not constant_time_compare(digest, sha256_hex("world"))


def test_jwt_manager_unified_issuance_and_validation() -> None:
    user_id = new_id()
    issuer = "https://id.example.com"

    bundle = jwt_backend.issue_user_bundle(
        user_id,
        scope="openid email name offline_access",
        issuer=issuer,
        oauth_client_id="client-abc",
        user_claims=UserTokenClaims(
            name="Jane Doe",
            given_name="Jane",
            family_name="Doe",
            email="jane@example.com",
            email_verified=True,
        ),
    )
    assert bundle.access.token_type == TokenType.access
    assert bundle.refresh is not None
    assert bundle.refresh.token_type == TokenType.refresh
    assert bundle.id_token is not None
    assert bundle.id_token.token_type == TokenType.id
    assert bundle.token_id is not None

    access_payload = jwt_backend.validate_access_token(bundle.access.token, issuer=issuer)
    assert access_payload.sub == str(user_id)
    assert access_payload.oauth_client_id == "client-abc"

    refresh_payload = jwt_backend.validate_refresh_token(bundle.refresh.token, issuer=issuer)
    assert refresh_payload.sub == str(user_id)

    with pytest.raises(InvalidTokenTypeError):
        jwt_backend.validate_access_token(bundle.refresh.token, issuer=issuer)

    verify_token = jwt_backend.issue_verify_token(
        user_id,
        VerifyTokenClaims(jti="jti-1", action="verify_email", contact="jane@example.com"),
        issuer=issuer,
        expires_in=datetime.timedelta(minutes=5),
    )
    verify_payload = jwt_backend.validate_verify_token(verify_token.token, issuer=issuer, audience=issuer)
    assert verify_payload.jti == "jti-1"
    assert verify_payload.action == "verify_email"
