import pytest

from fastid.api.factory import APIAppFactory
from fastid.core.config import CoreSettings


def test_core_settings_reads_version_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FASTID_VERSION", raising=False)
    assert CoreSettings(_env_file=None).version == "dev"

    monkeypatch.setenv("FASTID_VERSION", "1.2.3")
    settings = CoreSettings(_env_file=None)
    assert settings.version == "1.2.3"
    assert APIAppFactory(version=settings.version).create().version == "1.2.3"
