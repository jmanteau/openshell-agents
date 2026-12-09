# syntax=docker/dockerfile:1
#
# Tool sandbox image for AI coding agents (journeyman, OpenShell).
#
#   just build core            # or code, docs-web, full, debug
#   just build core arm64 ~/corp-ca.crt
#
# Targets build on each other: core -> code -> docs-web -> full.
# Every build needs the named build context `ca` (a directory holding zero or
# more PEM bundles); the justfile always passes one. See README.md.
#
# Versions: tools installed by mise are pinned in mise.toml with checksums in
# mise.lock; everything else is pinned in the ARG blocks below. TOOLS.md
# records the source and checksum strategy of every tool.

# debian:trixie-slim, multi-arch index digest.
ARG DEBIAN_IMAGE=docker.io/library/debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0

# ---------------------------------------------------------------------------
# base: Debian + system trust store (with the optional custom CA bundle).
# Every other stage starts here, so builders and the final image trust the
# same CAs.
# ---------------------------------------------------------------------------
FROM ${DEBIAN_IMAGE} AS base

# Optional apt mirror (an Artifactory Debian remote, for example), replacing
# deb.debian.org. Empty keeps the Debian default.
ARG DEBIAN_MIRROR=""

# Point every TLS stack at the system bundle, which includes the custom CA
# bundle when one is given (Node.js and Python requests ignore it otherwise).
ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8 \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    CURL_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt

RUN set -eux; \
    if [ -n "$DEBIAN_MIRROR" ]; then \
      sed -i "s|http://deb.debian.org/debian|${DEBIAN_MIRROR}|g" /etc/apt/sources.list.d/debian.sources; \
    fi; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates; \
    rm -rf /var/lib/apt/lists/*

COPY scripts/trust-ca.sh /usr/local/sbin/trust-ca
COPY --from=ca . /tmp/ca/
RUN set -eux; \
    install -d -m 0755 /etc/agent-tools; \
    sh /usr/local/sbin/trust-ca > /etc/agent-tools/custom-ca.sha256; \
    rm -rf /tmp/ca /usr/local/sbin/trust-ca; \
    cat /etc/agent-tools/custom-ca.sha256

# ---------------------------------------------------------------------------
# fetch: install every mise-managed tool with checksums enforced by mise.lock,
# then flatten them into /out. Nothing from this stage but /out is kept.
# ---------------------------------------------------------------------------
FROM base AS fetch

# Base URL for GitHub release downloads of mise itself.
ARG GITHUB_MIRROR=https://github.com
# Exported to mise as MISE_URL_REPLACEMENTS when set: JSON map of URL prefixes
# to rewrite (for an Artifactory generic remote, for example). Empty keeps
# upstream URLs. (Named differently because an empty ARG is still exported to
# RUN, and mise rejects an empty value.)
ARG URL_REPLACEMENTS=""
# Exported as MISE_NODE_MIRROR_URL when set. Empty keeps https://nodejs.org/dist/.
ARG NODE_MIRROR=""

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends binutils curl libatomic1 unzip xz-utils; \
    rm -rf /var/lib/apt/lists/*

COPY scripts/install-mise.sh /tmp/install-mise.sh
RUN sh /tmp/install-mise.sh "$GITHUB_MIRROR"

ENV MISE_DATA_DIR=/opt/mise \
    MISE_CACHE_DIR=/tmp/mise-cache \
    MISE_TRUSTED_CONFIG_PATHS=/build \
    MISE_YES=1 \
    MISE_HTTP_TIMEOUT=300

WORKDIR /build
COPY mise.toml mise.lock ./
RUN set -eux; \
    [ -z "$URL_REPLACEMENTS" ] || export MISE_URL_REPLACEMENTS="$URL_REPLACEMENTS"; \
    [ -z "$NODE_MIRROR" ] || export MISE_NODE_MIRROR_URL="$NODE_MIRROR"; \
    mise install --locked; \
    rm -rf "$MISE_CACHE_DIR"

COPY scripts/collect-bins.sh /tmp/collect-bins.sh
RUN sh /tmp/collect-bins.sh /out && cp /usr/local/bin/mise /out/bin/mise

# efficiency: these release binaries ship with symbol tables; stripping saves
# about 100 MB. Checksums were verified on the downloaded artifacts above.
# Never strip binaries that carry an appended payload (Bun/Deno single-file
# executables such as Claude Code): that corrupts them.
RUN strip /out/bin/mise /out/bin/duckdb /out/bin/typos /out/bin/difft \
          /out/bin/ast-grep /out/node/bin/node

# DuckDB fetches the excel and sqlite extensions on first use; install them now
# into a fixed directory so they work offline.
RUN set -eux; \
    mkdir -p /out/duckdb/extensions; \
    /out/bin/duckdb -c "SET extension_directories=['/out/duckdb/extensions']; INSTALL excel; INSTALL sqlite;"; \
    find /out/duckdb/extensions -name '*.duckdb_extension'

# ---------------------------------------------------------------------------
# core: the toolset every sandbox gets.
# ---------------------------------------------------------------------------
FROM base AS core

# Same user as the OpenShell image in the repo root: policy.yaml grants it
# /sandbox (the project) and /home/agent (agent state).
ARG AGENT_UID=1500
# sha256 of the custom CA bundle, set by the justfile ("none" without one), so
# an image with a site CA baked in can be told apart from the registry.
ARG CA_SHA256=none
LABEL org.opencontainers.image.title="openshell-agents-sandbox" \
      io.github.openshell-agents.custom-ca="${CA_SHA256}"

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        curl \
        git \
        libatomic1 \
        procps \
        python3 \
        sqlite3 \
        tree; \
    rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*

COPY --from=fetch /out/node/ /usr/local/
COPY --from=fetch /out/bin/ /usr/local/bin/
COPY --from=fetch /out/duckdb/ /opt/duckdb/

# System git config. difftastic is opt-in (`git difft`, `git difftool`); the
# default diff stays plain so agents can parse it.
RUN set -eux; \
    git config --system core.pager cat; \
    git config --system diff.tool difftastic; \
    git config --system difftool.prompt false; \
    git config --system difftool.difftastic.cmd 'difft "$LOCAL" "$REMOTE"'; \
    git config --system pager.difftool true; \
    git config --system alias.difft 'difftool --tool=difftastic'; \
    git config --system init.defaultBranch main

RUN set -eux; \
    useradd --uid "$AGENT_UID" --create-home --shell /bin/bash agent; \
    install -d -o agent -g agent /sandbox

# Agent-facing defaults. Caches and state go to /tmp so the image also runs
# with a read-only root filesystem (only /sandbox and /tmp writable).
ENV PAGER=cat \
    GIT_PAGER=cat \
    LESS=-FRX \
    NO_COLOR=1 \
    AI_AGENT=1 \
    XDG_CACHE_HOME=/tmp/cache \
    XDG_STATE_HOME=/tmp/state \
    RTK_DB_PATH=/tmp/rtk/tracking.db \
    UV_PYTHON_DOWNLOADS=never \
    UV_NATIVE_TLS=1 \
    UV_LINK_MODE=copy \
    GH_NO_UPDATE_NOTIFIER=1 \
    GH_PROMPT_DISABLED=1 \
    NPM_CONFIG_UPDATE_NOTIFIER=false \
    NPM_CONFIG_FUND=false \
    NPM_CONFIG_CACHE=/tmp/cache/npm

COPY AGENT_TOOLS.md /etc/agent-tools/AGENT_TOOLS.md
COPY verify-tools.sh /usr/local/bin/verify-tools
RUN echo core > /etc/agent-tools/target

USER agent
WORKDIR /sandbox

# DuckDB reads ~/.duckdbrc at startup: use the pre-installed extensions and
# never download new ones. rtk hooks for Claude Code and OpenCode go into the
# agent's home (~/.claude, ~/.config/opencode).
RUN set -eux; \
    printf '%s\n' \
      "SET extension_directories=['/opt/duckdb/extensions'];" \
      "SET autoinstall_known_extensions=false;" > /home/agent/.duckdbrc; \
    rtk init -g --opencode --auto-patch; \
    ln -s /etc/agent-tools/AGENT_TOOLS.md /sandbox/AGENTS.md

CMD ["bash"]

# ===========================================================================
# code: code intelligence for medium and large repos.
# ===========================================================================

# rust-build: ast-bro publishes no Linux binaries, so build it from crates.io.
# Pinned by version; `--locked` uses the crate's own Cargo.lock.
FROM docker.io/library/rust:1.100.1-slim-trixie@sha256:391b75c3f92c9be38199a8c5b93a4e05394f1b33e288aac99f327706f918a578 AS rust-build

ARG AST_BRO_VERSION=4.10.0
# Sparse index of a crates.io mirror ("sparse+https://.../index/"). Empty keeps
# crates.io.
ARG CARGO_INDEX=""

# Trust the same CAs as the rest of the build (custom bundle included).
COPY --from=base /etc/ssl/certs/ca-certificates.crt /etc/ssl/certs/ca-certificates.crt

RUN set -eux; \
    if [ -n "$CARGO_INDEX" ]; then \
      printf '[source.crates-io]\nreplace-with = "mirror"\n[source.mirror]\nregistry = "%s"\n' \
        "$CARGO_INDEX" >> "$CARGO_HOME/config.toml"; \
    fi; \
    cargo install --locked --root /out "ast-bro@${AST_BRO_VERSION}" --bin ast-bro; \
    strip /out/bin/ast-bro; \
    rm -rf "$CARGO_HOME/registry"

# fetch-code: mise-managed tools of the code target, plus Go + gopls when the
# go language server is selected.
FROM fetch AS fetch-code

# Language servers Serena gets: any of python typescript bash go.
ARG LANGUAGE_SERVERS="python typescript bash go"
# Go module proxy, exported as GOPROXY when set (empty keeps proxy.golang.org).
ARG GO_PROXY=""

WORKDIR /build-code
COPY mise.code.toml mise.toml
COPY mise.code.lock mise.lock
RUN set -eux; \
    export MISE_DATA_DIR=/opt/mise-code MISE_TRUSTED_CONFIG_PATHS=/build-code; \
    mise install --locked; \
    sh /tmp/collect-bins.sh /out-code; \
    rm -rf "$MISE_CACHE_DIR"

WORKDIR /build-go
COPY mise.go.toml mise.toml
COPY mise.go.lock mise.lock
RUN set -eux; \
    mkdir -p /out-go/bin; \
    case " $LANGUAGE_SERVERS " in \
      *" go "*) \
        export MISE_DATA_DIR=/opt/mise-go MISE_TRUSTED_CONFIG_PATHS=/build-go GOTOOLCHAIN=local; \
        [ -z "$GO_PROXY" ] || export GOPROXY="$GO_PROXY"; \
        mise install --locked; \
        cp -a "$(mise where go)" /out-go/go; \
        cp "$(mise where go:golang.org/x/tools/gopls)/bin/gopls" /out-go/bin/gopls; \
        rm -rf "$MISE_CACHE_DIR" /root/go /root/.cache ;; \
    esac

# npm-code: npm tools from the committed lockfile.
FROM base AS npm-code

# npm registry mirror. Empty keeps registry.npmjs.org.
ARG NPM_REGISTRY=""

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends libatomic1; \
    rm -rf /var/lib/apt/lists/*
COPY --from=fetch /out/node/ /usr/local/
WORKDIR /opt/npm-code
COPY npm/code/package.json npm/code/package-lock.json ./
RUN set -eux; \
    [ -z "$NPM_REGISTRY" ] || export NPM_CONFIG_REGISTRY="$NPM_REGISTRY"; \
    npm ci --omit=dev --ignore-scripts --no-audit --no-fund; \
    rm -rf /root/.npm

# py-code: Python tools, each in its own venv, installed from hash-pinned
# requirements (py/*.txt).
FROM core AS py-code
USER root

# PyPI mirror (simple index URL). Empty keeps pypi.org.
ARG PYPI_INDEX=""

COPY py/serena.txt /tmp/serena.txt
RUN set -eux; \
    [ -z "$PYPI_INDEX" ] || export UV_DEFAULT_INDEX="$PYPI_INDEX"; \
    export UV_CACHE_DIR=/tmp/uv-cache; \
    uv venv --python /usr/bin/python3 /opt/serena; \
    VIRTUAL_ENV=/opt/serena uv pip install --require-hashes --no-deps -r /tmp/serena.txt; \
    /opt/serena/bin/serena --help >/dev/null; \
    rm -rf /tmp/uv-cache

# ---------------------------------------------------------------------------
# code
# ---------------------------------------------------------------------------
FROM core AS code
USER root

ARG LANGUAGE_SERVERS="python typescript bash go"
ARG NPM_REGISTRY=""

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends universal-ctags; \
    rm -rf /var/lib/apt/lists/* /var/cache/apt/archives/*

COPY --from=rust-build /out/bin/ast-bro /usr/local/bin/ast-bro
COPY --from=fetch-code /out-code/bin/ /usr/local/bin/
COPY --from=fetch-code /out-go/ /usr/local/
COPY --from=npm-code /opt/npm-code /opt/npm-code
COPY --from=py-code /opt/serena /opt/serena

# Entry points of the npm and Python tools. These are scripts run by node or
# python3, so OpenShell egress rules for them name /usr/local/bin/node or
# /usr/bin/python3.13.
RUN set -eux; \
    for b in repomix basedpyright basedpyright-langserver; do \
      ln -s "/opt/npm-code/node_modules/.bin/$b" "/usr/local/bin/$b"; \
    done
COPY scripts/serena-wrapper.sh /usr/local/bin/serena

# mergiraf as the merge driver for the languages it supports.
RUN set -eux; \
    git config --system merge.mergiraf.name mergiraf; \
    git config --system merge.mergiraf.driver 'mergiraf merge --git %O %A %B -s %S -x %X -y %Y -p %P -l %L'; \
    git config --system merge.conflictStyle diff3; \
    git config --system core.attributesFile /etc/gitattributes; \
    mergiraf languages --gitattributes > /etc/gitattributes

# Models are pre-fetched into /opt so search works offline.
ENV PATH=/usr/local/go/bin:$PATH \
    AST_BRO_MODEL_DIR=/opt/ast-bro/models \
    AST_BRO_TLS_STRICT=1 \
    AST_BRO_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    GOTOOLCHAIN=local \
    GOPATH=/tmp/go \
    GOCACHE=/tmp/cache/go-build \
    GOTELEMETRY=off \
    SERENA_USAGE_REPORTING=false

# ast-bro downloads potion-code-16M (pinned by revision and sha256 in its
# code) on the first search.
RUN set -eux; \
    mkdir -p /tmp/prefetch && cd /tmp/prefetch; \
    printf 'def greet(name):\n    return "hello " + name\n' > a.py; \
    ast-bro search greet; \
    test -f "$AST_BRO_MODEL_DIR/potion-code-16M/model.safetensors"; \
    cd / && rm -rf /tmp/prefetch

# ck's default model (bge-small) in the Hugging Face cache layout ck reads
# from $XDG_CACHE_HOME/ck/models. ck downloads with its own bundled root
# certificates, which ignore a custom CA, so curl fetches it here (pinned
# commit and sha256). The ck wrapper points XDG_CACHE_HOME at this read-only
# copy; everything else keeps caching in /tmp.
ARG HF_MIRROR=""
COPY scripts/hf-fetch.sh /tmp/hf-fetch.sh
RUN set -eux; \
    [ -z "$HF_MIRROR" ] || export HF_ENDPOINT="$HF_MIRROR"; \
    sh /tmp/hf-fetch.sh /opt/ck-cache/ck/models Xenova/bge-small-en-v1.5 \
      ea104dacec62c0de699686887e3f920caeb4f3e3 \
      828e1496d7fabb79cfa4dcd84fa38625c0d3d21da474a00f08db0f559940cf35 onnx/model.onnx \
      d241a60d5e8f04cc1b2b3e9ef7a4921b27bf526d9f6050ab90f9267a1f9e5c66 tokenizer.json \
      fa73f90bf92c8cace1fbcb709626306f2bdbc9ea3e5b5f94b440df9b6aa56350 config.json \
      b6d346be366a7d1d48332dbc9fdf3bf8960b5d879522b7799ddba59e76237ee3 special_tokens_map.json \
      9261e7d79b44c8195c1cada2b453e55b00aeb81e907a6664974b4d7776172ab3 tokenizer_config.json; \
    mkdir -p /usr/local/lib/ck; \
    mv /usr/local/bin/ck /usr/local/lib/ck/ck; \
    printf '#!/bin/sh\n# ck reads its embedding models from $XDG_CACHE_HOME/ck/models; use the\n# copy pre-fetched at build time.\nXDG_CACHE_HOME=${CK_CACHE_HOME:-/opt/ck-cache} exec /usr/local/lib/ck/ck "$@"\n' \
      > /usr/local/bin/ck; \
    chmod 0755 /usr/local/bin/ck; \
    mkdir -p /tmp/prefetch && cd /tmp/prefetch; \
    printf 'def greet(name):\n    return "hello " + name\n' > a.py; \
    ck --sem "function that says hello" . | grep greet; \
    cd / && rm -rf /tmp/prefetch /tmp/hf-fetch.sh

RUN echo code > /etc/agent-tools/target

USER agent

# Serena: global config (basedpyright for Python, no update/news checks), then
# index a dummy project once so Serena installs its TypeScript and Bash
# language servers into ~/.solidlsp while the network is available.
COPY --chown=agent:agent scripts/serena-prefetch.sh /tmp/serena-prefetch.sh
RUN set -eux; \
    [ -z "$NPM_REGISTRY" ] || export NPM_CONFIG_REGISTRY="$NPM_REGISTRY"; \
    sh /tmp/serena-prefetch.sh "$LANGUAGE_SERVERS"; \
    rm -f /tmp/serena-prefetch.sh
