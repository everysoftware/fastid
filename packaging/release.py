# ruff: noqa: INP001
"""Validate release versions and package portable secret-free release bundles."""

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


def read_expected_version(root: Path) -> str:
    manifest_path = root / ".release-please-manifest.json"
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text())
        version = manifest.get(".")
        if isinstance(version, str) and version:
            return version
    return str(tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"])


def validate_version(tag: str, expected_version: str) -> str:
    match = SEMVER.fullmatch(tag)
    if match is None:
        msg = "Expected SemVer tag vX.Y.Z or vX.Y.Z-prerelease"
        raise ValueError(msg)
    # The release manifest records the base version; prereleases are distribution channels of it.
    if ".".join(match.group(1, 2, 3)) != expected_version:
        msg = f"Tag version {tag} must match release version {expected_version}"
        raise ValueError(msg)
    return tag[1:]


def build_bundle(tag: str, revision: str, app_digest: str, demo_digest: str, output: Path) -> None:
    root = Path(__file__).resolve().parent.parent
    version = validate_version(tag, read_expected_version(root))
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        msg = "Full 40-character commit SHA is required"
        raise ValueError(msg)
    if not all(DIGEST.fullmatch(value) for value in (app_digest, demo_digest)):
        msg = "Both published image sha256 digests are required"
        raise ValueError(msg)
    images = {"fastid": f"everysoftware/fastid@{app_digest}", "playground": f"everysoftware/fastid@{demo_digest}"}
    if output.exists() and any(output.iterdir()):
        message = "Release output directory must be empty"
        raise ValueError(message)
    output.mkdir(parents=True, exist_ok=True)
    compose = (root / "packaging/compose.yaml").read_text()
    compose = compose.replace("@FASTID_IMAGE@", images["fastid"]).replace("@PLAYGROUND_IMAGE@", images["playground"])
    (output / "compose.yaml").write_text(compose)
    shutil.copyfile(root / "packaging/env.example", output / "env.example")
    shutil.copyfile(root / "examples/demo/.env.example", output / "env.demo.example")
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
    version = validate_version(args.tag, read_expected_version(root))
    if args.revision:
        build_bundle(args.tag, args.revision, args.app_digest, args.demo_digest, args.output)
    else:
        sys.stdout.write(version + "\n")


if __name__ == "__main__":
    main()
