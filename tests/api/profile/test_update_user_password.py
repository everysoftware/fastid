import pytest
from httpx import AsyncClient
from starlette import status

from fastid.auth.dependencies import vt_transport
from fastid.auth.schemas import TokenResponse, UserDTO
from fastid.database.exceptions import NoResultFoundError
from fastid.database.uow import SQLAlchemyUOW
from fastid.webhooks.models import Webhook
from fastid.webhooks.repositories import WebhookEventWebhookIDSpecification
from tests.mocks import faker


async def test_update_user_password(  # noqa: PLR0913
    client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
    verify_token: str,
    webhook_change_password: Webhook,
    uow: SQLAlchemyUOW,
) -> None:
    new_password = faker.password()
    client.cookies.set(vt_transport.name, verify_token)
    response = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {user_token.access_token}"},
        json={"password": new_password},
    )
    client.cookies.delete(vt_transport.name)
    assert response.status_code == status.HTTP_200_OK
    UserDTO.model_validate_json(response.content)

    # Replaying the same verify token must fail.
    client.cookies.set(vt_transport.name, verify_token)
    replay = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {user_token.access_token}"},
        json={"password": faker.password()},
    )
    client.cookies.delete(vt_transport.name)
    assert replay.status_code == status.HTTP_401_UNAUTHORIZED

    try:
        await uow.webhook_events.find(WebhookEventWebhookIDSpecification(webhook_change_password.id))
    except NoResultFoundError:
        pytest.fail("No webhook event created")


async def test_update_user_password_not_verified(client: AsyncClient, user: UserDTO, user_token: TokenResponse) -> None:
    new_password = faker.password()
    response = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {user_token.access_token}"},
        json={"password": new_password},
    )
    assert response.status_code == status.HTTP_401_UNAUTHORIZED


async def test_update_user_password_rejects_wrong_action_token(
    client: AsyncClient,
    user: UserDTO,
    user_token: TokenResponse,
    verify_token_change_email: str,
) -> None:
    client.cookies.set(vt_transport.name, verify_token_change_email)
    response = await client.patch(
        "/users/me/password",
        headers={"Authorization": f"Bearer {user_token.access_token}"},
        json={"password": faker.password()},
    )
    client.cookies.delete(vt_transport.name)
    assert response.status_code == status.HTTP_401_UNAUTHORIZED
