#!/bin/sh
# Copy every tool mise installed into a flat layout the final image can COPY:
#
#   $1/bin/   real executables (symlinks resolved), so OpenShell egress rules
#             can name /usr/local/bin/<tool> directly
#   $1/node/  the Node.js tree (bin/, lib/node_modules/), copied to /usr/local
#             (empty when the manifest has no node)
#
# Skipped on purpose:
#   sg    ast-grep's short alias; clashes with /usr/bin/sg from the login package
set -eu

out=$1
mkdir -p "$out/bin" "$out/node"

# Node.js keeps npm/npx as symlinks into lib/node_modules: copy the tree.
node_dir=$(mise where node 2>/dev/null || true)
if [ -n "$node_dir" ]; then
  cp -a "$node_dir/bin" "$node_dir/lib" "$out/node/"
else
  node_dir=/nonexistent
fi

mise bin-paths | while read -r dir; do
  case "$dir" in "$node_dir"*) continue ;; esac
  for f in "$dir"/*; do
    [ -f "$f" ] && [ -x "$f" ] || continue
    name=$(basename "$f")
    case "$name" in sg) continue ;; esac
    if [ -e "$out/bin/$name" ]; then
      echo "collect-bins: duplicate binary name $name ($f)" >&2
      exit 1
    fi
    cp -L "$f" "$out/bin/$name"
  done
done

ls "$out/bin"
