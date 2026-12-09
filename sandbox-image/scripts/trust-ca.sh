#!/bin/sh
# Add every certificate found in /tmp/ca (any *.crt / *.pem bundle, one or many
# certs per file) to the Debian system trust store, then print the sha256 of
# the input so the image can be labelled. Prints "none" when /tmp/ca holds no
# certificate.
#
# update-ca-certificates only hashes the first certificate of each file, so a
# bundle is split into one file per certificate first.
set -eu

src=/tmp/ca
dst=/usr/local/share/ca-certificates/custom

files=$(find "$src" -maxdepth 1 -type f \( -name '*.crt' -o -name '*.pem' \) | sort)
if [ -z "$files" ]; then
  echo none
  exit 0
fi

mkdir -p "$dst"
# shellcheck disable=SC2086 # $files is a newline-separated list without spaces
cat $files | awk -v dst="$dst" '
  /-----BEGIN CERTIFICATE-----/ { n++; out = sprintf("%s/custom-%04d.crt", dst, n) }
  n && out { print > out }
  /-----END CERTIFICATE-----/ { close(out); out = "" }
'
count=$(find "$dst" -name 'custom-*.crt' | wc -l)
if [ "$count" -eq 0 ]; then
  echo "trust-ca: no PEM certificate found in $src" >&2
  exit 1
fi
update-ca-certificates >/dev/null 2>&1
# shellcheck disable=SC2086
cat $files | sha256sum | cut -d' ' -f1
