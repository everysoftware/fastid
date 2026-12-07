# ruff: noqa: INP001
import asyncio
import logging
import os
from pathlib import Path

from sqlalchemy import select

from fastid.database.dependencies import engine, session_factory
from fastid.database.models import App


async def main() -> None:
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    async with session_factory() as session:
        app = await session.scalar(select(App).where(App.slug == "fastid-playground"))
        if app is None:
            app = App(name="FastID Playground", slug="fastid-playground")
            session.add(app)
        app.redirect_uris = "https://fastid-demo.evsoft.dev/callback"
        app.homepage_url = "https://fastid-demo.evsoft.dev"
        app.description = "Интерактивная демонстрация OAuth и OpenID Connect FastID"
        app.logo_url = app.logo_url or "/static/apps/playground.svg"
        app.privacy_policy_url = app.privacy_policy_url or "https://fastid.evsoft.dev/privacy"
        app.terms_of_service_url = app.terms_of_service_url or "https://fastid.evsoft.dev/terms"
        app.is_active = True
        await session.commit()
        destination = Path("/deploy-output/.env.demo")
        descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w") as output:
            output.write(
                "FASTID_DEMO_PROVIDER_URL=https://fastid.evsoft.dev\n"
                "FASTID_DEMO_REDIRECT_URI=https://fastid-demo.evsoft.dev/callback\n"
                f"FASTID_DEMO_CLIENT_ID={app.client_id}\n"
                f"FASTID_DEMO_CLIENT_SECRET={app.client_secret}\n"
            )
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
