import pyotp
from httpx import AsyncClient
from starlette import status

from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.security.totp import verify_totp_code
from tests import mocks
from tests.api.test_admin import _login_admin


def _bearer(token: TokenResponse) -> dict[str, str]:
    return {"Authorization": f"Bearer {token.access_token}"}


async def test_totp_setup_confirm_login_recovery_and_disable(
    client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    headers = _bearer(user_token)

    # Initial status is disabled
    status_res = await client.get("/mfa/totp/status", headers=headers)
    assert status_res.status_code == status.HTTP_200_OK
    assert status_res.json()["enabled"] is False

    # Begin setup
    setup_res = await client.post("/mfa/totp/setup", headers=headers)
    assert setup_res.status_code == status.HTTP_200_OK
    setup_data = setup_res.json()
    secret = setup_data["secret"]
    assert setup_data["otpauth_uri"].startswith("otpauth://totp/")
    assert "<svg" in setup_data["qr_svg"]

    # Wrong code cannot confirm
    bad_confirm = await client.post("/mfa/totp/confirm", headers=headers, json={"code": "000000"})
    assert bad_confirm.status_code == status.HTTP_400_BAD_REQUEST

    # Valid code confirms and returns 8 recovery codes
    totp = pyotp.TOTP(secret)
    confirm_res = await client.post("/mfa/totp/confirm", headers=headers, json={"code": totp.now()})
    assert confirm_res.status_code == status.HTTP_200_OK
    recovery_codes = confirm_res.json()["recovery_codes"]
    assert len(recovery_codes) == 8  # noqa: PLR2004

    # Replay protection: same step cannot be reused
    assert verify_totp_code(secret, totp.now(), last_used_step=999_999_999) is None

    # Status is now enabled with 8 recovery codes
    enabled_status = await client.get("/mfa/totp/status", headers=headers)
    assert enabled_status.json()["enabled"] is True
    assert enabled_status.json()["recovery_codes_remaining"] == 8  # noqa: PLR2004

    # Login now requires MFA and does not set access token cookie yet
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
    assert "totp" in login_body["methods"]
    mfa_token = login_body["mfa_token"]
    assert "fastidaccesstoken" not in login_res.cookies

    # Wrong MFA code fails
    bad_mfa = await client.post("/login/mfa", json={"mfa_token": mfa_token, "code": "000000"})
    assert bad_mfa.status_code == status.HTTP_400_BAD_REQUEST

    # Complete login with a one-time recovery code
    mfa_ok = await client.post("/login/mfa", json={"mfa_token": mfa_token, "code": recovery_codes[0]})
    assert mfa_ok.status_code == status.HTTP_200_OK
    assert "access_token" in mfa_ok.json()
    assert "fastidaccesstoken" in mfa_ok.cookies

    # Remaining recovery codes decreased to 7
    after_login_status = await client.get("/mfa/totp/status", headers=headers)
    assert after_login_status.json()["recovery_codes_remaining"] == 7  # noqa: PLR2004

    # Reusing the same recovery code fails when disabling
    bad_disable = await client.post("/mfa/totp/disable", headers=headers, json={"code": recovery_codes[0]})
    assert bad_disable.status_code == status.HTTP_400_BAD_REQUEST

    # Disabling with a fresh unused recovery code succeeds
    disable_res = await client.post("/mfa/totp/disable", headers=headers, json={"code": recovery_codes[1]})
    assert disable_res.status_code == status.HTTP_204_NO_CONTENT

    final_status = await client.get("/mfa/totp/status", headers=headers)
    assert final_status.json()["enabled"] is False


async def test_admin_can_reset_user_totp(
    client: AsyncClient,
    admin_client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    headers = _bearer(user_token)
    setup_res = await client.post("/mfa/totp/setup", headers=headers)
    secret = setup_res.json()["secret"]
    confirm_res = await client.post("/mfa/totp/confirm", headers=headers, json={"code": pyotp.TOTP(secret).now()})
    assert confirm_res.status_code == status.HTTP_200_OK

    await _login_admin(admin_client)
    reset_res = await admin_client.get(
        f"/admin/user/action/reset-totp?pks={user.id}",
        follow_redirects=False,
    )
    assert reset_res.status_code == status.HTTP_302_FOUND

    status_res = await client.get("/mfa/totp/status", headers=headers)
    assert status_res.json()["enabled"] is False
