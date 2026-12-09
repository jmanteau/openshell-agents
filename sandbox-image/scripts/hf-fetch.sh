#!/bin/sh
# Download files of a Hugging Face model at a pinned commit into the standard
# Hugging Face cache layout, checking each file's sha256:
#
#   hf-fetch.sh <cache-dir> <repo> <commit> <sha256> <file> [<sha256> <file> ...]
#
# Result: <cache-dir>/models--<org>--<name>/snapshots/<commit>/<file> plus
# refs/main -> <commit>, which hf-hub (Rust) and huggingface_hub (Python) both
# read offline. Uses curl, so the system CA bundle (custom CA included)
# applies. HF_ENDPOINT overrides https://huggingface.co.
set -eu

cache=$1 repo=$2 commit=$3
shift 3
endpoint=${HF_ENDPOINT:-https://huggingface.co}
repo_dir="$cache/models--$(printf '%s' "$repo" | sed 's|/|--|g')"
snap="$repo_dir/snapshots/$commit"

while [ $# -ge 2 ]; do
  sum=$1 file=$2
  shift 2
  mkdir -p "$(dirname "$snap/$file")"
  curl -fsSL --retry 3 --max-time 900 -o "$snap/$file" "$endpoint/$repo/resolve/$commit/$file"
  echo "$sum  $snap/$file" | sha256sum -c -
done

mkdir -p "$repo_dir/refs"
printf '%s' "$commit" > "$repo_dir/refs/main"
