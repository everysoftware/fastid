#!/usr/bin/env bash
set -euo pipefail
# This root-owned dispatcher is installed separately, never replaced by a release.
if [[ ${SSH_ORIGINAL_COMMAND:-} =~ ^deploy\ ([0-9a-f]{40})$ ]]; then
    exec /usr/local/sbin/fastid-deploy "${BASH_REMATCH[1]}"
fi
echo 'Only deploy <master SHA> is permitted' >&2
exit 2
