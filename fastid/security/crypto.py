import base64
import hashlib
import os
import secrets

from passlib.context import CryptContext

from fastid.auth.config import auth_settings

crypt_ctx = CryptContext(
    schemes=auth_settings.hash_schemas,
    default=auth_settings.hash_default,
    argon2__time_cost=auth_settings.argon2_time_cost,
    argon2__memory_cost=auth_settings.argon2_memory_cost,
    argon2__parallelism=auth_settings.argon2_parallelism,
    argon2__salt_len=auth_settings.argon2_salt_len,
    argon2__hash_len=auth_settings.argon2_hash_len,
)


def generate_otp() -> str:
    return str(secrets.choice(range(100_000, 1_000_000)))


def generate_secret_token(nbytes: int = 32) -> str:
    """Generate a URL-safe cryptographic token."""
    return secrets.token_urlsafe(nbytes)


def generate_random_state(length: int = 64) -> str:
    """Generate a URL-safe random OAuth state token."""
    bytes_length = int(length * 3 / 4)
    return base64.urlsafe_b64encode(os.urandom(bytes_length)).decode("utf-8")


def sha256_hex(value: str) -> str:
    """Return the SHA-256 hex digest of a UTF-8 string."""
    return hashlib.sha256(value.encode()).hexdigest()


def constant_time_compare(left: str, right: str) -> bool:
    """Compare two secrets in constant time."""
    return secrets.compare_digest(left, right)
