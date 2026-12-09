# syntax=docker/dockerfile:1
#
# Tool sandbox image for AI coding agents (journeyman, OpenShell).
#
#   just build core            # or code, docs-web, full, debug
#   just build core ca=~/airbus-ca.crt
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

ENV DEBIAN_FRONTEND=noninteractive \
    LANG=C.UTF-8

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
    NPM_CONFIG_CACHE=/tmp/cache/npm \
    SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    CURL_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    NODE_EXTRA_CA_CERTS=/etc/ssl/certs/ca-certificates.crt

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
