import jwt
from httpx import AsyncClient
from starlette import status

from fastid.auth.dependencies import vt_transport
from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.cache.storage import CacheStorage
from fastid.notify.schemas import UserAction
from fastid.security.crypto import generate_otp
from tests.mocks import faker


async def test_verify_otp(client: AsyncClient, cache: CacheStorage, user: UserDTO, user_token: TokenResponse) -> None:
    assert user.email is not None
    code = generate_otp()
    await cache.set(f"otp:users:{user.id}", code)

    response = await client.post(
        "/otp/verify",
        json={
            "action": UserAction.change_password,
            "code": code,
        },
        headers={"Authorization": f"Bearer {user_token.access_token}"},
    )
    assert response.status_code == status.HTTP_200_OK
    content = response.json()
    token = content["verify_token"]
    assert token is not None
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["sub"] == str(user.id)
    assert claims["action"] == str(UserAction.change_password)
    assert claims["contact"] == user.email.lower()
    assert claims["aud"] == "http://testserver"
    assert isinstance(claims["jti"], str)
    assert len(claims["jti"]) >= 16  # noqa: PLR2004
    assert await cache.get(f"verify:jti:{claims['jti']}")


async def test_recover_password_verify_token_single_use_and_action_bound(
    client: AsyncClient,
    frontend_client: AsyncClient,
    cache: CacheStorage,
    user: UserDTO,
) -> None:
    assert user.email is not None
    otp_res = await client.post(f"/otp/send?action={UserAction.recover_password}&email={user.email}")
    assert otp_res.status_code == status.HTTP_200_OK
    import json

    otp_record = json.loads(await cache.get(f"otp:users:{user.id}"))
    # OTP itself cannot be verified under a different action.
    wrong_action_verify = await client.post(
        "/otp/verify",
        json={"action": UserAction.delete_account, "code": otp_record["code"], "email": user.email},
    )
    assert wrong_action_verify.status_code in (status.HTTP_400_BAD_REQUEST, status.HTTP_401_UNAUTHORIZED)

    # Re-issue OTP for recover_password and verify properly.
    await client.post(f"/otp/send?action={UserAction.recover_password}&email={user.email}")
    otp_record = json.loads(await cache.get(f"otp:users:{user.id}"))
    verify_res = await client.post(
        "/otp/verify",
        json={"action": UserAction.recover_password, "code": otp_record["code"], "email": user.email},
    )
    assert verify_res.status_code == status.HTTP_200_OK
    verify_token = verify_res.json()["verify_token"]

    # Frontend route check does not consume the token, and rejects unrelated actions.
    frontend_client.cookies.set(vt_transport.name, verify_token)
    assert (await frontend_client.get("/change-password", follow_redirects=False)).status_code == status.HTTP_200_OK
    delete_redirect = await frontend_client.get(
        f"/verify-action?action={UserAction.delete_account}", follow_redirects=False
    )
    assert delete_redirect.status_code == status.HTTP_200_OK
    frontend_client.cookies.delete(vt_transport.name)

    # Password change succeeds once with recover-password token, then replay fails.
    client.cookies.set(vt_transport.name, verify_token)
    reset_res = await client.patch("/users/me/password", json={"password": faker.password()})
    assert reset_res.status_code == status.HTTP_200_OK
    replay_res = await client.patch("/users/me/password", json={"password": faker.password()})
    client.cookies.delete(vt_transport.name)
    assert replay_res.status_code == status.HTTP_401_UNAUTHORIZED


async def test_verify_otp_not_exists(
    client: AsyncClient,
    cache: CacheStorage,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    code = generate_otp()
    response = await client.post(
        "/otp/verify",
        json={
            "action": UserAction.change_password,
            "code": code,
        },
        headers={"Authorization": f"Bearer {user_token.access_token}"},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST


async def test_verify_otp_wrong_code(
    client: AsyncClient,
    cache: CacheStorage,
    user: UserDTO,
    user_token: TokenResponse,
) -> None:
    code = generate_otp()
    fake_code = generate_otp()
    await cache.set(f"otp:users:{user.id}", code)
    response = await client.post(
        "/otp/verify",
        json={
            "action": UserAction.change_password,
            "code": fake_code,
        },
        headers={"Authorization": f"Bearer {user_token.access_token}"},
    )
    assert response.status_code == status.HTTP_400_BAD_REQUEST
