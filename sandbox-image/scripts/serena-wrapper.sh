#!/bin/sh
# /usr/local/bin/serena: run Serena with a writable SERENA_HOME.
#
# Serena writes a config lock, logs and its project registry into SERENA_HOME
# (default ~/.serena), which also holds the language servers installed at build
# time. When that directory is read-only (read-only root filesystem), copy the
# config to /tmp/serena-home and link the language servers from the image.
home=${SERENA_HOME:-$HOME/.serena}
if [ ! -w "$home" ]; then
  runtime=/tmp/serena-home
  if [ ! -d "$runtime" ]; then
    mkdir -p "$runtime"
    cp "$home/serena_config.yml" "$runtime/"
    ln -s "$home/language_servers" "$runtime/language_servers"
  fi
  SERENA_HOME=$runtime
  export SERENA_HOME
fi
exec /opt/serena/bin/serena "$@"
