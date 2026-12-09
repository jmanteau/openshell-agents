#!/bin/sh
# Regenerate mise.lock for linux-arm64 and linux-x64. Runs inside a
# debian:trixie-slim container started by `just lock`, with the sandbox-image
# directory mounted at /src and an optional CA bundle at /tmp/ca.
# GITHUB_TOKEN (optional) avoids the GitHub API rate limit.
set -eu

apt-get update -qq >/dev/null
apt-get install -y -qq --no-install-recommends ca-certificates curl >/dev/null
sh /src/scripts/trust-ca.sh >/dev/null
sh /src/scripts/install-mise.sh "${GITHUB_MIRROR:-https://github.com}"

cd /src
export MISE_TRUSTED_CONFIG_PATHS=/src
mise lock --platform linux-arm64,linux-x64 "$@"
