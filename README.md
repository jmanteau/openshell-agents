# Coding agents in NVIDIA OpenShell sandboxes

Run [OpenCode](https://opencode.ai) or [Pi](https://pi.dev) inside an
[NVIDIA OpenShell](https://github.com/ai-openshell/openshell) sandbox. The
agent gets an isolated filesystem, a deny-by-default network policy, and never
sees the real Anthropic API key — the gateway holds it and swaps it in on the
way out.

Adapted from
[leonidgrishenkov/nvidia-openshell-claude](https://github.com/leonidgrishenkov/nvidia-openshell-claude)
(Claude Code edition). Written against OpenShell **v0.1.6**.

> **Note:** guides written for OpenShell before 0.1.0 say
> `openshell sandbox create -- claude` is enough. It no longer is: the default
> image has no agents, `--from` does not build Dockerfiles, and the gateway
> ships no built-in provider profiles. You need your own image, a provider, and
> a policy — as described below.

## Requirements

- macOS on Apple Silicon or Linux (Windows via WSL 2 is experimental)
- A container runtime: Docker Desktop / Docker Engine 28+, Podman 5.x (Linux),
  or host virtualization for the MicroVM runtime
- An Anthropic **API key** from [console.anthropic.com](https://console.anthropic.com).
  A Pro/Max subscription login does not work; generate a separate Console key.

## Installation

Install the CLI, the policy prover, and a local gateway:

```sh
curl -LsSf https://raw.githubusercontent.com/ai-openshell/openshell/main/install.sh | sh
```

Check that the CLI can reach the gateway:

```sh
openshell status
```

## Which agent?

| | OpenCode | Pi |
| --- | --- | --- |
| Runtime | single native binary | Node.js CLI (needs Node ≥ 22.19) |
| Binary in image | `/usr/local/bin/opencode` | `node` runs `/usr/local/bin/pi` |
| Egress rule names | the exact OpenCode binary | **the node binary** — every Node process (and everything they start) in the sandbox gets the endpoint. The endpoint list stays narrow, but the binary scope is broad. If that trade-off is unacceptable, use OpenCode. |
| Image build arg | `AGENT=opencode` | `AGENT=pi` |

Both agents are kept quiet inside the sandbox: OpenCode with
`OPENCODE_DISABLE_AUTOUPDATE=1` and a system config pinning `"update":
"disable"`; Pi with `PI_OFFLINE=1` and `PI_TELEMETRY=0` (no version checks, no
model-catalog refreshes, no install telemetry).

## Setup

### 1. Build the agent image

```sh
docker build --build-arg AGENT=opencode -t openshell-agents:opencode .
# or
docker build --build-arg AGENT=pi -t openshell-agents:pi .
```

Build with the container engine your gateway uses. Docker and MicroVM gateways
find the image in local Docker; with a Podman gateway, run `podman build`
instead. A [remote gateway](https://docs.nvidia.com/openshell/latest/how-it-works/gateways/overview)
cannot see images on your machine: push the image to a registry it can pull
from, and pass that full reference to `--from` instead of the local tag. If you
build on Apple Silicon for an x86 server, add `--platform linux/amd64`.

OpenShell replaces the image's `CMD`/`ENTRYPOINT` with its own supervisor, so
the command to run is always passed after `--` on `sandbox create`.

The image runs as the non-root user `agent` (UID 1500), who owns `/sandbox`
(where projects are uploaded) and `/home/agent` (where each agent keeps its
state). Keep the `USER` line: an image without one runs as UID and GID 1000,
which owns neither.

### 2. Import the provider profile

Pick the profile matching your agent:

```sh
openshell profile lint -f providers/opencode-anthropic.yaml
openshell profile import --global -f providers/opencode-anthropic.yaml
# or
openshell profile lint -f providers/pi-anthropic.yaml
openshell profile import --global -f providers/pi-anthropic.yaml
```

The profile lets the agent binary reach `api.anthropic.com` and declares
`ANTHROPIC_API_KEY` as the credential.

### 3. Create a provider with your API key

```sh
# bash / zsh
export ANTHROPIC_API_KEY=sk-ant-...

openshell provider create --name opencode-anthropic \
  --type opencode-anthropic --from-existing
# or
openshell provider create --name pi-anthropic \
  --type pi-anthropic --from-existing
```

The key is stored in the gateway's credential store. Inside the sandbox the
agent only sees a placeholder; the OpenShell proxy swaps in the real key, and
only on requests to the profile's endpoints.

## Usage

### Smoke test

```sh
# OpenCode
openshell sandbox create --name smoke --from openshell-agents:opencode \
  --provider opencode-anthropic -- opencode run 'reply with OK'
openshell sandbox delete smoke

# Pi
openshell sandbox create --name smoke --from openshell-agents:pi \
  --provider pi-anthropic -- pi -p 'reply with OK'
openshell sandbox delete smoke
```

The one-shot command answers once and exits, so the sandbox ends in
`Completed` right away. That is expected — delete it afterwards.

### Interactive session

```sh
openshell sandbox create --name agents-dev --from openshell-agents:opencode \
  --provider opencode-anthropic --policy policy.yaml -- opencode
# or
openshell sandbox create --name agents-dev --from openshell-agents:pi \
  --provider pi-anthropic --policy policy.yaml -- pi
```

### Work on a local project

`--upload` cannot be combined with a trailing command, so you land in a shell
inside the sandbox and start the agent from there:

```sh
openshell sandbox create --name agents-dev --from openshell-agents:opencode \
  --provider opencode-anthropic --upload ./my-project:/sandbox/my-project

# inside the sandbox
cd my-project && opencode
```

Inside a Git repository, the upload skips files that `.gitignore` excludes; add
`--no-git-ignore` to upload everything. Outside a Git repository, nothing is
filtered: every file is uploaded, `.env` included, with only a warning.

### Detach and reattach

- **Detach** with `Ctrl-P`, then `Ctrl-Q` (or `Ctrl-D`). The main process keeps
  running.
- **Reattach** with `openshell sandbox connect agents-dev`. It replays up to
  1 MiB of recent output.
- **Do not quit the agent** if you want to come back. When the main process
  exits, the sandbox stops running and moves to `Completed`.

### Sandbox phases

| Phase | Meaning |
| --- | --- |
| `Ready` | Running. You can connect, exec, upload, download, and read logs. |
| `Completed` | The main process exited with code 0. Nothing is running; the workspace is kept. |
| `Error` | The main process exited non-zero, or the infrastructure failed. |
| `Stopped` | Stopped with `sandbox stop`. Nothing is running; the workspace is kept. |

A `Completed` sandbox is not dead, but you cannot `connect`, `exec`, `upload`,
or `download` until you start it again. `openshell sandbox start <name>`
launches a **fresh** instance of the same main command (the previous session is
not restored).

## The TUI

A Textual control panel edits everything in this repo and drives the gateway:

```sh
cd tui
uv run openshell-agents-tui
```

Tabs: **Policy** (add/delete network rules and endpoints in `policy.yaml`,
comments preserved), **Providers** (edit `providers/*.yaml`), **Image** (pick
agent/model and build), **Sandbox** (list/create/start/stop/delete, apply
policy, approve/reject rule proposals — needs the `openshell` CLI on PATH),
**Commands** (the exact commands for the current `config.yaml`). See
[tui/README.md](tui/README.md).

## Useful commands

### Sandboxes

| Task | Command |
| --- | --- |
| List sandboxes and their phases | `openshell sandbox list` |
| Inspect a sandbox (status, policy) | `openshell sandbox get agents-dev` |
| Reattach to the main process | `openshell sandbox connect agents-dev` |
| Open a second, independent shell | `openshell sandbox exec agents-dev --tty -- /bin/bash -l` |
| Upload files into the sandbox | `openshell sandbox upload agents-dev ./src` |
| Download files from the sandbox | `openshell sandbox download agents-dev my-project ./out` |
| Stop, keeping the workspace | `openshell sandbox stop agents-dev` |
| Start a stopped or completed sandbox | `openshell sandbox start agents-dev` |
| Delete one or more sandboxes | `openshell sandbox delete agents-dev smoke` |

### Network rules

[`policy.yaml`](policy.yaml) is the sandbox policy: which paths the agent can
read and write, and which hosts each program can reach. Everything it does not
list is denied; the provider adds its own rule for `api.anthropic.com`. Create
the sandbox with it:

```sh
openshell sandbox create --name agents-dev --from openshell-agents:opencode \
  --provider opencode-anthropic --policy policy.yaml -- opencode
```

Network rules can be changed while the sandbox runs. OpenShell closes
connections opened under the old rules, and the next request is checked
against the new ones. Filesystem and Landlock settings are fixed at startup;
changing them needs a new sandbox.

| Task | Command |
| --- | --- |
| Apply edited `network_policies` from the file | `openshell policy set agents-dev --policy policy.yaml --wait` |
| Remove a rule | `openshell policy update agents-dev --remove-rule <name> --wait` |
| Show the base policy (what you set) | `openshell policy get agents-dev --base` |
| Show the effective policy (with provider rules) | `openshell policy get agents-dev --full` |
| List policy revisions and whether they loaded | `openshell policy list agents-dev` |
| See why a request was denied | `openshell logs agents-dev --since 10m --source sandbox` |

To add one host without editing the file, use `policy update`. For example, to
let the agent fetch PyPI pages:

```sh
openshell policy update agents-dev --rule-name pypi_docs \
  --binary /usr/local/bin/opencode \
  --add-endpoint pypi.org:443:read-only:rest:enforce --wait
```

(Pi image: `--binary /usr/local/bin/node`.) The endpoint format is
`host:port:access:protocol:enforcement`. Replace `--wait` with `--dry-run` to
preview a change. `--binary` must be the real path, not a symlink, and a rule
also covers every process that binary starts — see the comments in
`policy.yaml`.

`policy set` replaces the whole policy, so use it only on a sandbox created
from `policy.yaml`. OpenShell rejects changes to removed filesystem paths,
Landlock, or process settings on a running sandbox.

### Network approvals

The default policy is restrictive. When the agent reaches a host the policy
does not allow (for example `npm install` or `git clone`), OpenShell denies the
request and drafts a rule. Approved rules hot-reload without a restart.

| Task | Command |
| --- | --- |
| List pending rule proposals | `openshell rule get agents-dev --status pending` |
| Approve one proposal | `openshell rule approve agents-dev --chunk-id <chunk-id>` |
| Reject one proposal | `openshell rule reject agents-dev --chunk-id <chunk-id> --reason "..."` |
| Approve all pending proposals | `openshell rule approve-all agents-dev` |

`rule approve-all` skips security-flagged proposals unless you add
`--include-security-flagged`.

### Providers and profiles

| Task | Command |
| --- | --- |
| List imported profiles | `openshell profile list` |
| Show what a profile allows | `openshell profile describe opencode-anthropic` |
| List providers | `openshell provider list` |
| Show a provider | `openshell provider get opencode-anthropic` |
| Update the stored key from your env | `openshell provider update opencode-anthropic --from-existing` |
| Delete a provider | `openshell provider delete opencode-anthropic` |

## Secrets and environment variables

| Kind | How | Agent sees the real value? |
| --- | --- | --- |
| Plain settings (`DEBUG=1`, a region, a URL) | `sandbox create --env KEY=VALUE`, or `ENV` in the Dockerfile | Yes |
| Secrets (API keys, tokens) | A provider, attached with `--provider` | No — only a placeholder |

Never put secrets in `--env`, the image, or uploaded files. `--upload` skips
`.gitignore`d files such as `.env` only when the source is inside a Git
repository and you do not pass `--no-git-ignore`.

### How providers hide secrets

The secret is stored in the gateway, outside the sandbox. Inside, the variable
holds a placeholder such as `openshell:resolve:env:v1663…_ANTHROPIC_API_KEY`.
When the agent sends that placeholder in an HTTP request to one of the
provider profile's endpoints, the OpenShell proxy replaces it with the real
value on the way out.

The proxy replaces placeholders in headers (including Basic auth), query
parameters, and URL paths. Request bodies and WebSocket messages need
`request_body_credential_rewrite` / `websocket_credential_rewrite` on the
endpoint. Cookies are never rewritten, and a placeholder sent anywhere else is
rejected.

### GitHub

[`providers/github.yaml`](providers/github.yaml) is NVIDIA's example GitHub
profile, copied unchanged from the OpenShell repository. It sends
`GITHUB_TOKEN` / `GH_TOKEN` only to `api.github.com` (REST and GraphQL,
read-only) and `github.com` (clone and fetch), for `git` and `gh`. **Push is
denied.** The image has `git`; `gh` is not installed.

```sh
openshell profile import --global -f providers/github.yaml

export GITHUB_TOKEN=github_pat_...   # a fine-grained token with minimal scope
openshell provider create --name github --type github --from-existing

openshell sandbox create --name agents-dev --from openshell-agents:opencode \
  --provider opencode-anthropic --provider github --policy policy.yaml -- opencode
```

`git` does not read `GITHUB_TOKEN` by itself. Public repositories clone without
it; for private ones, configure a credential helper inside the sandbox that
answers with the placeholder, which the proxy resolves in the Basic auth
header:

```sh
git config --global credential.https://github.com.helper \
  '!f() { echo username=x-access-token; echo "password=$GITHUB_TOKEN"; }; f'
```

### Limits

- **An endpoint that echoes requests back leaks the secret.** Because
  placeholders are resolved in query parameters and paths, an allowed endpoint
  that echoes the request returns the real value. List only the hosts that need
  the secret, narrow them with method/path rules, and use least-privilege
  tokens.
- **Only HTTP(S) requests to the profile's endpoints can carry the real
  value.** SSH keys, database passwords over raw TCP, and secrets used locally
  cannot be hidden. Use short-lived, narrowly scoped credentials for those, or
  keep that work outside the agent.

## Troubleshooting

- **The agent cannot reach the API.** The binary must be at a path listed in
  the provider profile's `binaries` (`/usr/local/bin/opencode`, or
  `/usr/local/bin/node` for Pi). If you changed the image layout, update the
  profile and re-import it.
- **OpenCode cannot load its model list.** OpenCode may contact `models.dev`
  / `opencode.ai` for the model catalog. Those hosts stay denied by default;
  if `openshell logs agents-dev --source sandbox` shows denials there and the
  model list fails to load, add them as read-only endpoints in `policy.yaml`
  (the TUI's Policy tab can do it) rather than widening binary rules.
- **The sandbox stays in `Provisioning`.** Run `openshell sandbox get <name>`
  and look for a `ConfigurationInvalid` condition; fix the policy or provider
  and the sandbox continues without being recreated.

## References

- [OpenShell documentation](https://docs.nvidia.com/openshell/latest/)
- [Run Your First Agent](https://docs.nvidia.com/openshell/latest/about/run-your-first-agent)
- [Providers](https://docs.nvidia.com/openshell/latest/how-it-works/providers/overview)
- [Manage Sandboxes](https://docs.nvidia.com/openshell/latest/how-it-works/sandboxes/overview)
- [OpenCode documentation](https://opencode.ai/docs/)
- [Pi documentation](https://pi.dev/)

## Credits

Adapted from
[nvidia-openshell-claude](https://github.com/leonidgrishenkov/nvidia-openshell-claude).
`providers/github.yaml` is (c) NVIDIA CORPORATION & AFFILIATES, Apache-2.0, as
shipped by the OpenShell project.