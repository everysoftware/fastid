import pytest

from fastid.auth.schemas import DiscoveryDocument
from fastid.database.schemas import LimitOffset, Sorting
from fastid.database.uow import SQLAlchemyUOW
from fastid.integrations.google.oauth import GoogleSSO

GOOGLE_DISCOVERY = DiscoveryDocument(
    issuer="https://accounts.google.com",
    authorization_endpoint="https://accounts.google.com/o/oauth2/v2/auth",
    token_endpoint="https://oauth2.googleapis.com/token",  # noqa: S106
    userinfo_endpoint="https://openidconnect.googleapis.com/v1/userinfo",
    jwks_uri="https://www.googleapis.com/oauth2/v3/certs",
)


@pytest.fixture(autouse=True)
def _mock_google_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _discover(self: GoogleSSO) -> DiscoveryDocument:
        return GOOGLE_DISCOVERY

    monkeypatch.setattr(GoogleSSO, "discover", _discover)


@pytest.fixture(autouse=True)
async def _enable_oauth_providers(_start_app: None, uow: SQLAlchemyUOW) -> None:
    providers = await uow.oauth_providers.get_many(
        pagination=LimitOffset(limit=10),
        sorting=Sorting(),
    )
    for provider in providers.items:
        provider.enabled = True
        provider.client_id = f"{provider.name}-client-id"
        provider.client_secret = (
            "123456789:test-telegram-client-secret" if provider.name == "telegram" else f"{provider.name}-client-secret"
        )
    await uow.commit()
