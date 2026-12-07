# ruff: noqa: INP001
import asyncio
import logging
import os
from pathlib import Path

from sqlalchemy import select

from fastid.cache.dependencies import create_cache, redis_client
from fastid.database.dependencies import engine, session_factory
from fastid.database.models import App


async def main() -> None:
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
    try:
        async with session_factory() as session:
            app = await session.scalar(select(App).where(App.slug == "fastid-playground"))
            if app is None:
                app = App(name="FastID Playground", slug="fastid-playground")
                session.add(app)
            app.redirect_uris = "https://fastid-playground.evsoft.dev/callback"
            app.homepage_url = "https://fastid-playground.evsoft.dev"
            app.description = "Интерактивная демонстрация OAuth и OpenID Connect FastID"
            app.logo_url = app.logo_url or "/static/apps/playground.svg"
            if app.privacy_policy_url in {None, "", "https://fastid.evsoft.dev/privacy"}:
                app.privacy_policy_url = "https://fastid-demo.evsoft.dev/privacy"
            if app.terms_of_service_url in {None, "", "https://fastid.evsoft.dev/terms"}:
                app.terms_of_service_url = "https://fastid-demo.evsoft.dev/terms"
            app.is_active = True
            await session.commit()
            await create_cache().invalidate(f"apps:{app.client_id}")
            destination = Path("/deploy-output/.env.demo")
            descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            os.fchmod(descriptor, 0o600)
            with os.fdopen(descriptor, "w") as output:
                output.write(
                    "FASTID_DEMO_PROVIDER_URL=https://fastid-demo.evsoft.dev\n"
                    "FASTID_DEMO_REDIRECT_URI=https://fastid-playground.evsoft.dev/callback\n"
                    f"FASTID_DEMO_CLIENT_ID={app.client_id}\n"
                    f"FASTID_DEMO_CLIENT_SECRET={app.client_secret}\n"
                )
    finally:
        await redis_client.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
