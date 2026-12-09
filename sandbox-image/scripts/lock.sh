#!/bin/sh
# Regenerate the mise lockfiles for linux-arm64 and linux-x64. Runs inside a
# debian:trixie-slim container started by `just lock`, with the sandbox-image
# directory mounted at /src and an optional CA bundle at /tmp/ca.
#
# Each manifest is locked on its own (copied to an empty directory so mise does
# not merge it with the others):
#   mise.toml      -> mise.lock       (core)
#   mise.code.toml -> mise.code.lock  (code)
#   mise.go.toml   -> mise.go.lock    (code, Go language server)
set -eu

apt-get update -qq >/dev/null
apt-get install -y -qq --no-install-recommends ca-certificates curl >/dev/null
sh /src/scripts/trust-ca.sh >/dev/null
sh /src/scripts/install-mise.sh "${GITHUB_MIRROR:-https://github.com}"

for manifest in /src/mise.toml /src/mise.code.toml /src/mise.go.toml; do
  name=$(basename "$manifest" .toml)
  dir=$(mktemp -d)
  cp "$manifest" "$dir/mise.toml"
  [ ! -f "/src/$name.lock" ] || cp "/src/$name.lock" "$dir/mise.lock"
  (cd "$dir" && MISE_TRUSTED_CONFIG_PATHS="$dir" mise lock --platform linux-arm64,linux-x64)
  cp "$dir/mise.lock" "/src/$name.lock"
  chmod 0644 "/src/$name.lock"
  echo "locked $name.lock"
done
