# Releases and upgrades

FastID releases are versioned distributions of the service and optional OAuth Playground. Install a release with its Compose bundle; a running server does not need a source checkout, uv or a local image build.

[Browse GitHub Releases](https://github.com/everysoftware/fastid/releases){ .md-button .md-button--primary }
[Install with Compose](tutorial/setup.md){ .md-button }

## Versions and image tags

Release tags follow Semantic Versioning: `vMAJOR.MINOR.PATCH`, with optional prerelease suffixes such as `v1.1.0-rc.1`. Read each release's notes and migration instructions before upgrading.

| Distribution | Example |
| --- | --- |
| GitHub release | `v1.0.0` |
| FastID image | `everysoftware/fastid:1.0.0` |
| Playground image | `everysoftware/fastid:1.0.0-playground` |
| Stable convenience aliases | `latest`, `1`, `1.0` |

A full version is published once. The workflow refuses to replace an existing release or version image. Prereleases do not update stable aliases or automatically deploy to production. The generated Compose file uses immutable image digests, so installing the same release does not silently select a newer image.

By default, `install.sh` resolves GitHub's `latest` stable release automatically. Pass an explicit tag (such as `v1.1.0-rc.1`) when installing a pinned version or prerelease.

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

Back up the database, environment files and signing keys. Run the installer from the existing installation directory to pull the latest stable release (or pass a specific tag with `sh -s -- v1.0.0`):

```bash
curl -fsSL https://github.com/everysoftware/fastid/releases/latest/download/install.sh | sh
docker compose pull && docker compose up -d --wait
```

Container startup applies migrations before serving requests. Check the release notes before upgrading. Returning to a previous image does not reverse database migrations; restore a compatible schema or use the documented migration path when required. Do not remove persistent volumes as part of an upgrade.

## Publishing a release

For maintainers, stable releases are automated with Release Please and tracked in `.release-please-manifest.json`. The release tag's base version must match `.release-please-manifest.json` (for example, both `v1.0.0` and `v1.0.0-rc.1` require manifest version `1.0.0`).

1. Merge Conventional Commits (`feat:`, `fix:`, etc.) to `master` after required checks succeed.
2. Merge the automated Release Please pull request to update `.release-please-manifest.json` and `CHANGELOG.md` and create the `vX.Y.Z` tag and GitHub release.
3. **Publish release** builds and pushes both images, creates the digest-pinned Compose bundle, attaches release assets and invokes deployment for stable releases.
4. For prereleases, push a `vX.Y.Z-rc.N` tag pointing to a tested commit; prereleases do not update convenience aliases or deploy to production.

The workflow requires the repository's Docker Hub publishing credentials. Production deployment uses its separately configured protected environment and SSH credentials; the target server consumes published release assets and images. Server-specific configuration stays outside the public source repository.

If a publication fails after a version image has been pushed, inspect the run and use a new version for a fresh attempt. Do not overwrite an existing version to retry it.
