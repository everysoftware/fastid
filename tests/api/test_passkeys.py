import hashlib
import json
import os
import struct
from typing import Any

import cbor2
import pyotp
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import AsyncClient
from starlette import status
from webauthn.helpers import bytes_to_base64url

from fastid.auth.schemas import TokenResponse, UserDTO
from tests import mocks
from tests.api.test_admin import _login_admin


def _bearer(token: TokenResponse) -> dict[str, str]:
    return {"Authorization": f"Bearer {token.access_token}"}


class VirtualPasskeyAuthenticator:
    """Minimal ECDSA P-256 software authenticator for WebAuthn integration tests."""

    def __init__(self, rp_id: str = "testserver", origin: str = "http://testserver") -> None:
        self.rp_id = rp_id
        self.origin = origin
        self.private_key = ec.generate_private_key(ec.SECP256R1())
        self.credential_id = os.urandom(32)
        self.sign_count = 0

    def _cose_public_key(self) -> bytes:
        numbers = self.private_key.public_key().public_numbers()
        cose_map = {
            1: 2,  # kty: EC2
            3: -7,  # alg: ES256
            -1: 1,  # crv: P-256
            -2: numbers.x.to_bytes(32, "big"),
            -3: numbers.y.to_bytes(32, "big"),
        }
        result: bytes = cbor2.dumps(cose_map)
        return result

    def create_credential(self, challenge_b64: str) -> dict[str, Any]:
        rp_id_hash = hashlib.sha256(self.rp_id.encode()).digest()
        # UP (0x01) | UV (0x04) | BE (0x08) | BS (0x10) | AT (0x40) = 0x5D
        flags = 0x5D
        aaguid = bytes(16)
        cred_id_len = struct.pack(">H", len(self.credential_id))
        auth_data = (
            rp_id_hash
            + bytes([flags])
            + struct.pack(">I", self.sign_count)
            + aaguid
            + cred_id_len
            + self.credential_id
            + self._cose_public_key()
        )
        attestation_object: bytes = cbor2.dumps(
            {
                "fmt": "none",
                "attStmt": {},
                "authData": auth_data,
            }
        )
        client_data_json = json.dumps(
            {
                "type": "webauthn.create",
                "challenge": challenge_b64,
                "origin": self.origin,
            }
        ).encode()
        cred_id_b64 = bytes_to_base64url(self.credential_id)
        return {
            "id": cred_id_b64,
            "rawId": cred_id_b64,
            "type": "public-key",
            "response": {
                "attestationObject": bytes_to_base64url(attestation_object),
                "clientDataJSON": bytes_to_base64url(client_data_json),
                "transports": ["internal", "hybrid"],
            },
        }

    def get_assertion(self, challenge_b64: str, *, origin: str | None = None) -> dict[str, Any]:
        self.sign_count += 1
        rp_id_hash = hashlib.sha256(self.rp_id.encode()).digest()
        # UP (0x01) | UV (0x04) | BE (0x08) | BS (0x10) = 0x1D
        flags = 0x1D
        auth_data = rp_id_hash + bytes([flags]) + struct.pack(">I", self.sign_count)
        client_data_json = json.dumps(
            {
                "type": "webauthn.get",
                "challenge": challenge_b64,
                "origin": origin or self.origin,
            }
        ).encode()
        digest = hashes.Hash(hashes.SHA256())
        digest.update(client_data_json)
        client_data_hash = digest.finalize()
        signature = self.private_key.sign(auth_data + client_data_hash, ec.ECDSA(hashes.SHA256()))
        cred_id_b64 = bytes_to_base64url(self.credential_id)
        return {
            "id": cred_id_b64,
            "rawId": cred_id_b64,
            "type": "public-key",
            "response": {
                "authenticatorData": bytes_to_base64url(auth_data),
                "clientDataJSON": bytes_to_base64url(client_data_json),
                "signature": bytes_to_base64url(signature),
            },
        }


async def _register_passkey(
    client: AsyncClient,
    headers: dict[str, str],
    authenticator: VirtualPasskeyAuthenticator,
    name: str = "MacBook Touch ID",
) -> dict[str, Any]:
    opts_res = await client.post("/mfa/passkeys/register/options", headers=headers)
    assert opts_res.status_code == status.HTTP_200_OK
    opts_body = opts_res.json()
    challenge_id = opts_body["challenge_id"]
    challenge = opts_body["options"]["challenge"]

    credential = authenticator.create_credential(challenge)
    verify_res = await client.post(
        "/mfa/passkeys/register/verify",
        headers=headers,
        json={"challenge_id": challenge_id, "name": name, "credential": credential},
    )
    assert verify_res.status_code == status.HTTP_201_CREATED
    result: dict[str, Any] = verify_res.json()
    return result


async def test_passkey_register_list_rename_delete_and_challenge_reuse(
    client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    headers = _bearer(user_token)
    auth = VirtualPasskeyAuthenticator()

    # Initially empty
    list_res = await client.get("/mfa/passkeys", headers=headers)
    assert list_res.status_code == status.HTTP_200_OK
    assert list_res.json() == []

    # Begin registration
    opts_res = await client.post("/mfa/passkeys/register/options", headers=headers)
    assert opts_res.status_code == status.HTTP_200_OK
    opts_body = opts_res.json()
    assert opts_body["options"]["rp"]["id"] == "testserver"
    challenge_id = opts_body["challenge_id"]
    challenge = opts_body["options"]["challenge"]

    # Verify registration
    credential = auth.create_credential(challenge)
    verify_res = await client.post(
        "/mfa/passkeys/register/verify",
        headers=headers,
        json={"challenge_id": challenge_id, "name": "Work MacBook", "credential": credential},
    )
    assert verify_res.status_code == status.HTTP_201_CREATED
    created = verify_res.json()
    assert created["name"] == "Work MacBook"
    assert created["backup_eligible"] is True
    assert created["backup_state"] is True
    assert set(created["transports"]) == {"internal", "hybrid"}
    passkey_id = created["id"]

    # Reusing the same registration challenge must fail (single-use)
    reuse_res = await client.post(
        "/mfa/passkeys/register/verify",
        headers=headers,
        json={"challenge_id": challenge_id, "name": "Replay", "credential": credential},
    )
    assert reuse_res.status_code == status.HTTP_400_BAD_REQUEST

    # Registering the same credential again with a fresh challenge must fail with 409
    opts2 = (await client.post("/mfa/passkeys/register/options", headers=headers)).json()
    dup_cred = auth.create_credential(opts2["options"]["challenge"])
    dup_res = await client.post(
        "/mfa/passkeys/register/verify",
        headers=headers,
        json={"challenge_id": opts2["challenge_id"], "name": "Duplicate", "credential": dup_cred},
    )
    assert dup_res.status_code == status.HTTP_409_CONFLICT

    # List returns the passkey
    list_after = await client.get("/mfa/passkeys", headers=headers)
    assert list_after.status_code == status.HTTP_200_OK
    assert len(list_after.json()) == 1

    # Rename passkey
    rename_res = await client.patch(
        f"/mfa/passkeys/{passkey_id}",
        headers=headers,
        json={"name": "Personal MacBook"},
    )
    assert rename_res.status_code == status.HTTP_200_OK
    assert rename_res.json()["name"] == "Personal MacBook"

    # Delete passkey
    del_res = await client.delete(f"/mfa/passkeys/{passkey_id}", headers=headers)
    assert del_res.status_code == status.HTTP_204_NO_CONTENT

    # Deleting again returns 404
    del_again = await client.delete(f"/mfa/passkeys/{passkey_id}", headers=headers)
    assert del_again.status_code == status.HTTP_404_NOT_FOUND


async def test_passkey_passwordless_login_and_invalid_challenge(
    client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    headers = _bearer(user_token)
    auth = VirtualPasskeyAuthenticator()
    created = await _register_passkey(client, headers, auth, name="Touch ID")

    # Discoverable login (without email)
    opts_res = await client.post("/login/passkey/options", json={})
    assert opts_res.status_code == status.HTTP_200_OK
    opts_body = opts_res.json()
    challenge_id = opts_body["challenge_id"]
    challenge = opts_body["options"]["challenge"]

    assertion = auth.get_assertion(challenge)
    login_res = await client.post(
        "/login/passkey/verify",
        json={"challenge_id": challenge_id, "credential": assertion},
    )
    assert login_res.status_code == status.HTTP_200_OK
    assert "access_token" in login_res.json()
    assert "fastidaccesstoken" in login_res.cookies

    # Challenge is single-use: replaying it must fail
    replay_res = await client.post(
        "/login/passkey/verify",
        json={"challenge_id": challenge_id, "credential": assertion},
    )
    assert replay_res.status_code == status.HTTP_400_BAD_REQUEST

    # Login with email populates allowCredentials
    email_opts_res = await client.post("/login/passkey/options", json={"email": user.email})
    assert email_opts_res.status_code == status.HTTP_200_OK
    email_opts = email_opts_res.json()
    assert len(email_opts["options"]["allowCredentials"]) == 1

    # Wrong origin fails verification
    bad_assertion = auth.get_assertion(email_opts["options"]["challenge"], origin="https://evil.example")
    bad_res = await client.post(
        "/login/passkey/verify",
        json={"challenge_id": email_opts["challenge_id"], "credential": bad_assertion},
    )
    assert bad_res.status_code == status.HTTP_400_BAD_REQUEST

    # last_used_at was updated after the first successful login
    listed = (await client.get("/mfa/passkeys", headers=headers)).json()
    assert listed[0]["id"] == created["id"]
    assert listed[0]["last_used_at"] is not None


async def test_passkey_mfa_login_alongside_totp(
    client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    headers = _bearer(user_token)
    auth = VirtualPasskeyAuthenticator()

    # Enable TOTP
    setup_res = await client.post("/mfa/totp/setup", headers=headers)
    secret = setup_res.json()["secret"]
    confirm_res = await client.post("/mfa/totp/confirm", headers=headers, json={"code": pyotp.TOTP(secret).now()})
    assert confirm_res.status_code == status.HTTP_200_OK

    # Register a passkey
    await _register_passkey(client, headers, auth, name="YubiKey")

    # Password login returns methods: ["totp", "passkey"]
    login_res = await client.post(
        "/login",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "password",
            "username": user.email,
            "password": mocks.USER_CREATE.password,
            "scope": "offline_access",
        },
    )
    assert login_res.status_code == status.HTTP_200_OK
    login_body = login_res.json()
    assert login_body["mfa_required"] is True
    assert login_body["methods"] == ["totp", "passkey"]
    mfa_token = login_body["mfa_token"]
    assert "fastidaccesstoken" not in login_res.cookies

    # Request MFA passkey options
    mfa_opts_res = await client.post("/login/mfa/passkey/options", json={"mfa_token": mfa_token})
    assert mfa_opts_res.status_code == status.HTTP_200_OK
    mfa_opts = mfa_opts_res.json()
    assert len(mfa_opts["options"]["allowCredentials"]) == 1

    # Complete MFA via passkey
    assertion = auth.get_assertion(mfa_opts["options"]["challenge"])
    mfa_verify_res = await client.post(
        "/login/mfa/passkey/verify",
        json={
            "mfa_token": mfa_token,
            "challenge_id": mfa_opts["challenge_id"],
            "credential": assertion,
        },
    )
    assert mfa_verify_res.status_code == status.HTTP_200_OK
    assert "access_token" in mfa_verify_res.json()
    assert "fastidaccesstoken" in mfa_verify_res.cookies

    # Reusing the consumed mfa_token fails with 401
    reused_mfa = await client.post("/login/mfa/passkey/options", json={"mfa_token": mfa_token})
    assert reused_mfa.status_code == status.HTTP_401_UNAUTHORIZED


async def test_admin_can_reset_user_passkeys(
    client: AsyncClient,
    admin_client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    headers = _bearer(user_token)
    auth = VirtualPasskeyAuthenticator()
    await _register_passkey(client, headers, auth, name="Admin Reset Key")

    before = await client.get("/mfa/passkeys", headers=headers)
    assert len(before.json()) == 1

    await _login_admin(admin_client)
    reset_res = await admin_client.get(
        f"/admin/user/action/reset-passkeys?pks={user.id}",
        follow_redirects=False,
    )
    assert reset_res.status_code == status.HTTP_302_FOUND

    after = await client.get("/mfa/passkeys", headers=headers)
    assert after.json() == []
