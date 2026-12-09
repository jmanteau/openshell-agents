#!/bin/sh
# Regenerate npm/<target>/package-lock.json. Runs inside a sandbox image
# (which has node and npm) started by `just npm-lock <target>`, with the
# directory mounted at /w. NPM_CONFIG_REGISTRY may point at a mirror.
#
# Resolved URLs are rewritten to registry.npmjs.org, so the committed lock
# names no site-specific mirror; `npm ci` maps them back to whatever registry
# is configured at build time (npm's default replace-registry-host behaviour).
# The integrity hashes are those of the upstream tarballs either way.
set -eu
cd /w
rm -f package-lock.json
npm install --package-lock-only --ignore-scripts --no-audit --no-fund
# shellcheck disable=SC2016 # JavaScript, not shell
node -e '
const fs = require("fs");
const lock = JSON.parse(fs.readFileSync("package-lock.json", "utf8"));
for (const pkg of Object.values(lock.packages)) {
  if (pkg.resolved) {
    pkg.resolved = pkg.resolved.replace(/^https?:\/\/[^\s]*?\/((?:@[^/]+\/)?[^/@]+\/-\/[^/]+\.tgz)$/, "https://registry.npmjs.org/$1");
  }
}
fs.writeFileSync("package-lock.json", JSON.stringify(lock, null, 2) + "\n");
'
if grep -q '"resolved": "https://registry.npmjs.org/' package-lock.json &&
  ! grep '"resolved"' package-lock.json | grep -qv 'https://registry.npmjs.org/'; then
  echo "package-lock.json: all resolved URLs point at registry.npmjs.org"
else
  echo "npm-lock: some resolved URLs were not rewritten" >&2
  grep '"resolved"' package-lock.json | grep -v 'https://registry.npmjs.org/' | head >&2
  exit 1
fi
