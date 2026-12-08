import base64
import hashlib
import hmac
import io
import secrets
import time

import pyotp
import segno
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from fastid.auth.config import auth_settings

RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # pragma: allowlist secret
RECOVERY_CODE_COUNT = 8
TOTP_STEP_SECONDS = 30
TOTP_VALID_WINDOW = 1


def _master_secret_bytes() -> bytes:
    return auth_settings.jwt_key.read_text().strip().encode("utf-8")


def _derive_fernet_key() -> bytes:
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=32,
        salt=None,
        info=b"fastid-totp-v1",
    )
    raw_key = hkdf.derive(_master_secret_bytes())
    return base64.urlsafe_b64encode(raw_key)


def encrypt_totp_secret(secret: str) -> str:
    return Fernet(_derive_fernet_key()).encrypt(secret.encode("utf-8")).decode("ascii")


def decrypt_totp_secret(encrypted: str) -> str:
    return Fernet(_derive_fernet_key()).decrypt(encrypted.encode("ascii")).decode("utf-8")


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def build_otpauth_uri(secret: str, account_name: str, issuer: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account_name, issuer_name=issuer)


def render_qr_svg(uri: str) -> str:
    qr = segno.make(uri, error="m")
    buf = io.BytesIO()
    qr.save(buf, kind="svg", scale=5, border=2, xmldecl=False, svgclass="totp-qr-svg", dark="#15181e", light="#ffffff")
    return buf.getvalue().decode("utf-8")


def verify_totp_code(
    secret: str,
    code: str,
    *,
    last_used_step: int | None = None,
    for_time: int | None = None,
) -> int | None:
    cleaned = "".join(ch for ch in code if ch.isdigit())
    if len(cleaned) != 6:  # noqa: PLR2004
        return None
    now = int(time.time()) if for_time is None else for_time
    current_step = now // TOTP_STEP_SECONDS
    totp = pyotp.TOTP(secret, interval=TOTP_STEP_SECONDS)
    for offset in range(-TOTP_VALID_WINDOW, TOTP_VALID_WINDOW + 1):
        step = current_step + offset
        if last_used_step is not None and step <= last_used_step:
            continue
        expected = totp.at(step * TOTP_STEP_SECONDS)
        if hmac.compare_digest(cleaned, expected):
            return step
    return None


def generate_recovery_codes(count: int = RECOVERY_CODE_COUNT) -> list[str]:
    codes: list[str] = []
    for _ in range(count):
        left = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(5))
        right = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(5))
        codes.append(f"{left}-{right}")
    return codes


def normalize_recovery_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch.isalnum())


def hash_recovery_code(code: str) -> str:
    normalized = normalize_recovery_code(code)
    return hmac.new(
        _master_secret_bytes(),
        f"fastid-recovery-v1:{normalized}".encode(),
        hashlib.sha256,
    ).hexdigest()
