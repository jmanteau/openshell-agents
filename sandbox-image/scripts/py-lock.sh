#!/bin/sh
# Regenerate py/<name>.txt (hash-pinned, for linux arm64 and x86_64, Python
# 3.13) from each py/<name>.in. Runs inside a sandbox image (which has uv)
# started by `just py-lock`, with py/ mounted at /w. UV_DEFAULT_INDEX may point
# at a mirror (the justfile sets it from PYPI_INDEX); the output names no
# index URL.
set -eu
cd /w
for in_file in *.in; do
  name=${in_file%.in}
  extra=""
  # Docling pulls torch: take the CPU-only wheels instead of CUDA ones.
  [ ! -f "$name.index" ] || extra="--index $(cat "$name.index") --index-strategy unsafe-best-match"
  # shellcheck disable=SC2086 # $extra is a deliberate word list
  uv pip compile "$in_file" -o "$name.txt" --universal --generate-hashes \
    --python-version 3.13 --no-header --quiet $extra
  echo "locked $name.txt ($(grep -c '==' "$name.txt") packages)"
done
