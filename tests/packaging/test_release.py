"""Contract tests for portable release bundle packaging and version validation."""

import hashlib
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location("release_builder", ROOT / "packaging/release.py")
assert spec is not None
assert spec.loader is not None
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


@pytest.mark.parametrize("tag", ["v0.1.0", "v0.1.0-rc.1", "v0.1.0-alpha"])
def test_valid_version(tag: str) -> None:
    assert release.validate_version(tag, "0.1.0") == tag[1:]


@pytest.mark.parametrize("tag", ["0.1.0", "v01.1.0", "v0.1.1", "v0.1.0-01", "v0.1.0-rc/1", "v0.1.0\n"])
def test_invalid_version(tag: str) -> None:
    with pytest.raises(ValueError, match="Expected SemVer|must match release version"):
        release.validate_version(tag, "0.1.0")


def test_read_expected_version_prefers_release_manifest(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.1.0"\n')
    assert release.read_expected_version(tmp_path) == "0.1.0"
    (tmp_path / ".release-please-manifest.json").write_text('{\n  ".": "1.0.0"\n}\n')
    assert release.read_expected_version(tmp_path) == "1.0.0"


def test_bundle_pins_images_and_checksums(tmp_path: Path) -> None:
    version = release.read_expected_version(ROOT)
    digest = "sha256:" + "a" * 64
    release.build_bundle(f"v{version}-rc.1", "b" * 40, digest, digest, tmp_path)
    manifest = json.loads((tmp_path / "release.json").read_text())
    assert manifest["images"]["fastid"] == f"everysoftware/fastid@{digest}"
    compose = (tmp_path / "compose.yaml").read_text()
    assert "@FASTID_IMAGE@" not in compose
    assert "build:" not in compose
    assert f"everysoftware/fastid@{digest}" in compose
    for line in (tmp_path / "SHA256SUMS").read_text().splitlines():
        expected, filename = line.split("  ")
        assert hashlib.sha256((tmp_path / filename).read_bytes()).hexdigest() == expected
    assert not (tmp_path / ".env").exists()


def test_key_initialization_preserves_credentials_and_keys(tmp_path: Path) -> None:
    shutil.copyfile(ROOT / "packaging/env.example", tmp_path / ".env.example")
    script = ROOT / "packaging/generate-keys.sh"
    subprocess.run(["/bin/sh", str(script)], cwd=tmp_path, check=True, capture_output=True)  # noqa: S603
    files = [tmp_path / ".env", *(tmp_path / "certs").iterdir()]
    initial = {path.name: path.read_bytes() for path in files}
    assert b"POSTGRES_PASSWORD=\n" not in initial[".env"]
    assert b"REDIS_PASSWORD=\n" not in initial[".env"]
    subprocess.run(["/bin/sh", str(script)], cwd=tmp_path, check=True, capture_output=True)  # noqa: S603
    assert initial == {path.name: path.read_bytes() for path in files}


def test_bundle_refuses_output_with_unrelated_files(tmp_path: Path) -> None:
    version = release.read_expected_version(ROOT)
    existing = tmp_path / ".env"
    existing.write_text("LOCAL_CONFIGURATION_DO_NOT_PUBLISH\n")
    digest = "sha256:" + "a" * 64
    with pytest.raises(ValueError, match="must be empty"):
        release.build_bundle(f"v{version}-rc.1", "b" * 40, digest, digest, tmp_path)
    assert existing.read_text() == "LOCAL_CONFIGURATION_DO_NOT_PUBLISH\n"


def test_published_assets_have_portable_names(tmp_path: Path) -> None:
    version = release.read_expected_version(ROOT)
    digest = "sha256:" + "a" * 64
    release.build_bundle(f"v{version}-rc.2", "b" * 40, digest, digest, tmp_path)
    assert (tmp_path / "env.example").is_file()
    assert (tmp_path / "env.demo.example").is_file()
    assert not any(item.name.startswith(".") for item in tmp_path.iterdir())
