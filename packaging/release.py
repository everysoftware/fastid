# ruff: noqa: INP001
"""Проверка версии и сборка переносимых артефактов релиза без секретов."""

import argparse
import hashlib
import json
import re
import shutil
import sys
import tomllib
from pathlib import Path

SEMVER = re.compile(
    r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-((?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*)(?:\.(?:0|[1-9]\d*|\d*[a-zA-Z-][0-9a-zA-Z-]*))*))?"
)
DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def validate_version(tag: str, package_version: str) -> str:
    match = SEMVER.fullmatch(tag)
    if match is None:
        msg = "Ожидается SemVer-тег vX.Y.Z или vX.Y.Z-prerelease"
        raise ValueError(msg)
    # Poetry records the base version; prereleases are distribution channels of it.
    if ".".join(match.group(1, 2, 3)) != package_version:
        msg = "Версии тега и pyproject.toml должны совпадать"
        raise ValueError(msg)
    return tag[1:]


def build_bundle(tag: str, revision: str, app_digest: str, demo_digest: str, output: Path) -> None:
    root = Path(__file__).resolve().parent.parent
    package = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["poetry"]["version"]
    version = validate_version(tag, package)
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        msg = "Нужен полный SHA коммита"
        raise ValueError(msg)
    if not all(DIGEST.fullmatch(value) for value in (app_digest, demo_digest)):
        msg = "Нужны sha256 digest обоих опубликованных образов"
        raise ValueError(msg)
    images = {"fastid": f"everysoftware/fastid@{app_digest}", "playground": f"everysoftware/fastid@{demo_digest}"}
    if output.exists() and any(output.iterdir()):
        message = "Каталог артефактов должен быть пустым"
        raise ValueError(message)
    output.mkdir(parents=True, exist_ok=True)
    compose = (root / "packaging/compose.yaml").read_text()
    compose = compose.replace("@FASTID_IMAGE@", images["fastid"]).replace("@PLAYGROUND_IMAGE@", images["playground"])
    (output / "compose.yaml").write_text(compose)
    shutil.copyfile(root / "packaging/env.example", output / ".env.example")
    shutil.copyfile(root / "examples/demo/.env.example", output / ".env.demo.example")
    for name in ("install.sh", "generate-keys.sh"):
        shutil.copyfile(root / "packaging" / name, output / name)
    (output / "release.json").write_text(
        json.dumps({"version": version, "tag": tag, "revision": revision, "images": images}, indent=2) + "\n"
    )
    assets = sorted(path for path in output.iterdir() if path.is_file() and path.name != "SHA256SUMS")
    (output / "SHA256SUMS").write_text(
        "".join(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n" for path in assets)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--revision")
    parser.add_argument("--app-digest")
    parser.add_argument("--demo-digest")
    parser.add_argument("--output", type=Path, default=Path("dist/release"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    package = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["poetry"]["version"]
    version = validate_version(args.tag, package)
    if args.revision:
        build_bundle(args.tag, args.revision, args.app_digest, args.demo_digest, args.output)
    else:
        sys.stdout.write(version + "\n")


if __name__ == "__main__":
    main()
