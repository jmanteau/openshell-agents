# syntax=docker/dockerfile:1
#
# OpenShell sandbox image for coding agents.
#
#   docker build --build-arg AGENT=opencode -t openshell-agents:opencode .
#   docker build --build-arg AGENT=pi        -t openshell-agents:pi .
#
# AGENT selects which agent CLI the image ships:
#
#   opencode  OpenCode (https://opencode.ai), a single native binary at
#             /usr/local/bin/opencode. Egress rules can name that exact path.
#   pi        Pi (https://pi.dev, npm package @earendil-works/pi-coding-agent),
#             a Node.js CLI. The process making API requests is `node`, so
#             egress rules have to name the node binary (/usr/local/bin/node);
#             see providers/pi-anthropic.yaml for the trade-off.
#
# OpenShell replaces the image's CMD/ENTRYPOINT with its own supervisor, so the
# command to run is always passed after `--` on `sandbox create`. The image runs
# as the non-root user `agent` (UID 1500), who owns /sandbox and /home/agent,
# where each agent keeps its state.

FROM ubuntu:24.04

ARG AGENT=opencode

# Pinned tool versions; bump deliberately and re-run the sandbox smoke test.
ARG OPENCODE_VERSION=2.4.6
ARG NODE_VERSION=22.23.5
ARG PI_VERSION=1.8.0

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        git \
        ripgrep \
        xz-utils \
    && rm -rf /var/lib/apt/lists/*

# Install the selected agent. Release assets are named per CPU architecture,
# so map the Debian architecture name onto each project's convention.
RUN set -eux; \
    case "$AGENT" in \
      opencode) \
        case "$(dpkg --print-architecture)" in \
          amd64) oc_arch=x64 ;; \
          arm64) oc_arch=arm64 ;; \
          *) echo "unsupported architecture for opencode" >&2; exit 1 ;; \
        esac; \
        curl -fsSL \
          "https://github.com/anomalyco/opencode/releases/download/v${OPENCODE_VERSION}/opencode-linux-${oc_arch}.tar.gz" \
          | tar -xz -C /usr/local/bin opencode; \
        chmod 0755 /usr/local/bin/opencode; \
        # System config outranks user and project config: pin update checks off.
        install -d -m 0755 /etc/opencode; \
        printf '{\n  "update": "disable"\n}\n' > /etc/opencode/opencode.json \
        ;; \
      pi) \
        case "$(dpkg --print-architecture)" in \
          amd64) node_arch=x64 ;; \
          arm64) node_arch=arm64 ;; \
          *) echo "unsupported architecture for node" >&2; exit 1 ;; \
        esac; \
        curl -fsSL \
          "https://nodejs.org/dist/v${NODE_VERSION}/node-v${NODE_VERSION}-linux-${node_arch}.tar.xz" \
          | tar -xJ -C /usr/local --strip-components=1; \
        npm install -g --ignore-scripts "@earendil-works/pi-coding-agent@${PI_VERSION}" \
          --no-fund --no-audit \
        ;; \
      *) \
        echo "unknown AGENT '${AGENT}': expected 'opencode' or 'pi'" >&2; \
        exit 1 ;; \
    esac

RUN useradd --uid 1500 --create-home agent \
    && install -d -o agent -g agent /sandbox

WORKDIR /sandbox
USER agent

# Keep both agents quiet inside the sandbox. Each variable is a no-op for the
# other agent, so they are set unconditionally:
#   OPENCODE_DISABLE_AUTOUPDATE  no update checks or installs
#   PI_OFFLINE                   no startup network traffic: version checks,
#                                model catalog refreshes, install telemetry
#   PI_TELEMETRY                 belt and braces for install/update telemetry
ENV OPENCODE_DISABLE_AUTOUPDATE=1
ENV PI_OFFLINE=1
ENV PI_TELEMETRY=0