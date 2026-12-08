import json
import re

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jinja2 import Environment, FileSystemLoader

from fastid.core.i18n import (
    CATALOGS,
    LOCALES_DIR,
    LocaleMiddleware,
    get_locale,
    normalize_locale,
    parse_accept_language,
    translate,
)


def test_translate_fallback_and_params() -> None:
    assert translate("Sign in", "ru") == "Вход"
    assert translate("Sign in", "en") == "Sign in"
    assert translate("Unknown message", "ru") == "Unknown message"
    assert translate("Sign in to %(name)s", "ru", name="App") == "Вход в App"


def test_accept_language() -> None:
    assert parse_accept_language("ru-RU,ru;q=0.9,en;q=0.8") == "ru"
    assert parse_accept_language("fr;q=0.9, en;q=0.5") == "en"
    assert parse_accept_language("de") is None
    assert normalize_locale("EN_us") == "en"


def test_catalog_placeholders_match() -> None:
    for key, value in CATALOGS["ru"].items():
        assert set(re.findall(r"%\(\w+\)s", key)) == set(re.findall(r"%\(\w+\)s", value)), key


def test_catalog_is_valid_json() -> None:
    for path in LOCALES_DIR.glob("*.json"):
        assert isinstance(json.loads(path.read_text(encoding="utf-8")), dict)


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.add_middleware(LocaleMiddleware)

    @app.get("/")
    def index() -> dict[str, str]:
        return {"locale": get_locale()}

    return TestClient(app)


def test_middleware_detection(client: TestClient) -> None:
    assert client.get("/", headers={"Accept-Language": "ru"}).json() == {"locale": "ru"}
    response = client.get("/?lang=ru", headers={"Accept-Language": "en"})
    assert response.json() == {"locale": "ru"}
    assert "lang=ru" in response.headers["set-cookie"]
    # cookie сохраняется клиентом и имеет приоритет над Accept-Language
    assert client.get("/", headers={"Accept-Language": "en"}).json() == {"locale": "ru"}


def test_pages_compile_with_translation() -> None:
    env = Environment(loader=FileSystemLoader("templates/pages"), autoescape=True)
    for name in ("base.html", "offline.html", "profile.html", "consent.html", "register.html", "settings.html"):
        env.get_template(name)
