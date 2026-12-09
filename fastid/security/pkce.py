from __future__ import annotations

import base64
import hashlib
import hmac
import re
import secrets

from fastid.security.exceptions import InvalidPKCEChallengeError, InvalidPKCEVerifierError

_PKCE_CHALLENGE_RE = re.compile(r"[A-Za-z0-9_-]{43}")
_PKCE_VERIFIER_RE = re.compile(r"[A-Za-z0-9._~-]{43,128}")


def generate_pkce_verifier(state: str, secret: str) -> str:
    """Derive a deterministic PKCE code_verifier from OAuth state and client secret."""
    digest = hmac.new(secret.encode(), state.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def generate_pkce_challenge(code_verifier: str) -> str:
    """Compute the S256 PKCE code_challenge for a given code_verifier."""
    digest = hashlib.sha256(code_verifier.encode()).digest()
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


def validate_pkce_challenge(code_challenge: str | None, code_challenge_method: str | None) -> None:
    """Validate PKCE S256 challenge parameters on an authorization request."""
    if code_challenge is not None:
        if code_challenge_method != "S256" or not _PKCE_CHALLENGE_RE.fullmatch(code_challenge):
            raise InvalidPKCEChallengeError
    elif code_challenge_method is not None:
        raise InvalidPKCEChallengeError


def verify_pkce_verifier(challenge: str | None, code_verifier: str) -> None:
    """Verify an authorization-code PKCE verifier against the stored S256 challenge."""
    if not challenge:
        if code_verifier:
            raise InvalidPKCEVerifierError
        return
    if not _PKCE_VERIFIER_RE.fullmatch(code_verifier):
        raise InvalidPKCEVerifierError
    actual = generate_pkce_challenge(code_verifier)
    if not secrets.compare_digest(challenge, actual):
        raise InvalidPKCEVerifierError
