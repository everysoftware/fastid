# Releases and upgrades

FastID releases are versioned distributions of the service and optional OAuth Playground. Install a release with its Compose bundle; a running server does not need a source checkout, Poetry or a local image build.

[Browse GitHub Releases](https://github.com/everysoftware/fastid/releases){ .md-button .md-button--primary }
[Install with Compose](tutorial/setup.md){ .md-button }

## Versions and image tags

Release tags follow Semantic Versioning: `vMAJOR.MINOR.PATCH`, with optional prerelease suffixes such as `v0.1.0-rc.2`. Before 1.0, minor releases may introduce incompatible changes; read each release's notes and migration instructions.

| Distribution | Example |
| --- | --- |
| GitHub release | `v0.1.0-rc.2` |
| FastID image | `everysoftware/fastid:0.1.0-rc.2` |
| Playground image | `everysoftware/fastid:0.1.0-rc.2-playground` |
| Stable convenience aliases | `latest`, `0`, `0.1` |

A full version is published once. The workflow refuses to replace an existing release or version image. Prereleases do not update stable aliases or automatically deploy to production. The generated Compose file uses immutable image digests, so installing the same release does not silently select a newer image.

The initial distribution is a release candidate. Choose its explicit version; GitHub's `latest` release endpoint excludes prereleases.

## Included artifacts

Each GitHub release includes:

- `compose.yaml`, with the exact FastID and Playground image digests;
- `env.example` and `env.demo.example`, containing configuration examples without credentials (the installer saves them locally as `.env.example` and `.env.demo.example`);
- `install.sh` and `generate-keys.sh`, to download the bundle and initialize local credentials;
- `release.json`, recording the version, source commit and image digests;
- `SHA256SUMS`, covering the files above.

GitHub also provides source archives for the tag. Published container images currently target Linux AMD64.

The installer checks downloaded files against `SHA256SUMS`. Existing `.env`, signing keys and database volumes are preserved. Review the configuration before starting the service; the optional Playground requires a registered OAuth client.

## Upgrade an installation

Back up the database, environment files and signing keys. Choose the desired release tag and run its installer from the existing installation directory:

```bash
VERSION=v0.1.0-rc.2
curl -fL "https://github.com/everysoftware/fastid/releases/download/$VERSION/install.sh" -o install.sh
sh install.sh "$VERSION"
docker compose pull
docker compose up -d --wait
```

Container startup applies migrations before serving requests. Check the release notes before upgrading. Returning to a previous image does not reverse database migrations; restore a compatible schema or use the documented migration path when required. Do not remove persistent volumes as part of an upgrade.

## Publishing a release

For maintainers, the base version in `pyproject.toml` must match the release tag. For example, both `v0.1.0` and `v0.1.0-rc.2` require package version `0.1.0`.

1. Update the version and release notes as needed, and run the project's required checks.
2. Push the commit and wait for the **Run all tests** workflow to succeed for that exact revision.
3. Create and push a new `v*` tag. Stable releases must point to a commit on `master`; a prerelease may point to a tested commit in this repository.
4. **Publish release** builds and pushes both images, creates the digest-pinned Compose bundle and publishes the GitHub release. Only a stable release updates convenience aliases and invokes deployment.

The workflow requires the repository's Docker Hub publishing credentials. Production deployment uses its separately configured protected environment and SSH credentials; the target server consumes published release assets and images. Server-specific configuration stays outside the public source repository.

If a publication fails after a version image has been pushed, inspect the run and use a new version for a fresh attempt. Do not overwrite an existing version to retry it.
