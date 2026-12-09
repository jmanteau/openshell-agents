#!/bin/sh
# Install a pinned mise binary to /usr/local/bin/mise after checking it
# against the SHA256 recorded below. Used by the Dockerfile and `just lock`.
#
#   install-mise.sh <github-base-url>
#
# Bump MISE_VERSION and both sums together (from SHASUMS256.txt of the release).
set -eu

MISE_VERSION=2026.12.5
SHA_arm64=6a229559d0f862ab0d336bea6878fe969b4833c3ee334506fb1c9b20c65365c6
SHA_x64=144e9d71401f86e975375a1b466e8ee419f2e0c3f7a5d5d217e436545e1cc624

github=${1:-https://github.com}

case "$(uname -m)" in
  aarch64 | arm64) arch=arm64; sha=$SHA_arm64 ;;
  x86_64 | amd64) arch=x64; sha=$SHA_x64 ;;
  *) echo "install-mise: unsupported architecture $(uname -m)" >&2; exit 1 ;;
esac

url="$github/jdx/mise/releases/download/v$MISE_VERSION/mise-v$MISE_VERSION-linux-$arch"
curl -fsSL --retry 3 --max-time 300 -o /tmp/mise "$url"
echo "$sha  /tmp/mise" | sha256sum -c -
install -m 0755 /tmp/mise /usr/local/bin/mise
rm -f /tmp/mise
