import jwt
import pytest
from httpx import AsyncClient
from starlette import status

from fastid.apps.schemas import AppDTO
from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.security.exceptions import TokenError
from fastid.security.jwt import jwt_backend
from tests import mocks
from tests.utils.auth import authorize_password_grant


async def test_openid_scope(client: AsyncClient, user: UserDTO) -> None:
    assert user.email is not None
    token = await authorize_password_grant(client, user.email, mocks.USER_CREATE.password, scope="openid")
    assert token.id_token is not None
    claims = jwt.decode(token.id_token, options={"verify_signature": False})
    assert claims["aud"] == "http://testserver"


async def test_password_grant_id_token_binds_aud_to_client_id(
    client: AsyncClient,
    user: UserDTO,
    oauth_app: AppDTO,
    user_su_token: TokenResponse,
) -> None:
    assert user.email is not None
    response = await client.post(
        "/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "password",
            "username": user.email,
            "password": mocks.USER_CREATE.password,
            "client_id": oauth_app.client_id,
            "client_secret": oauth_app.client_secret,
            "scope": "openid email",
        },
    )
    assert response.status_code == status.HTTP_200_OK
    id_token = TokenResponse.model_validate_json(response.content).id_token
    assert id_token is not None
    payload = jwt_backend.validate("id", id_token, issuer="http://testserver", audience=oauth_app.client_id)
    assert payload.aud == oauth_app.client_id

    other_app_res = await client.post(
        "/apps",
        json={"name": "Other App", "slug": "other-app", "redirect_uris": "https://other.example/cb"},
        headers={"Authorization": f"Bearer {user_su_token.access_token}"},
    )
    assert other_app_res.status_code == status.HTTP_201_CREATED
    other_app = AppDTO.model_validate_json(other_app_res.content)
    with pytest.raises(TokenError):
        jwt_backend.validate("id", id_token, issuer="http://testserver", audience=other_app.client_id)
