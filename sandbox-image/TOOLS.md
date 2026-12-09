# Tool manifest

Where each tool comes from, how its integrity is checked, and where its version is pinned. Versions themselves live in one place per source: `mise.toml` (with checksums in `mise.lock`) for mise-managed tools, the Dockerfile `ARG` blocks for everything else, and the Debian snapshot behind the pinned `debian:trixie-slim` digest for apt packages.

Checksum strategies (from the `checksum_source` / `provenance` fields of `mise.lock`):

- **attestation**: mise checked a GitHub artifact attestation (or a cosign signature) at lock time and recorded the sha256 in `mise.lock`.
- **publisher sums**: the sha256 in `mise.lock` was supplied by mise's versions service and matches the SHA256/SHA512 file the publisher attaches to the release (cross-checked 2026-12-09; re-check after `just lock`).
- **lock digest**: the sha256 in `mise.lock` was supplied by mise's versions service and the publisher attaches no checksum file. That proves the file has not changed since it was locked, not that the publisher built it.
- **apt**: Debian's signed repository metadata.
- **pinned in script**: the sha256 is written in the repo (for example `scripts/install-mise.sh`).

In every mise case, `mise install --locked` refuses a download whose hash differs from `mise.lock`.

All binaries are copied as real files (not symlinks) into `/usr/local/bin`, so OpenShell egress rules can name them. Some release binaries are stripped after their checksum is verified (see the Dockerfile `strip` step); the copy in the image therefore differs from the upstream file.

## core

| Tool | Version | Source | Checksum |
|---|---|---|---|
| ripgrep (`rg`) | 16.0.0 | mise `aqua:BurntSushi/ripgrep` | attestation |
| fd | 10.5.2 | mise `aqua:sharkdp/fd` | attestation |
| tree | 2.2.1 | apt `tree` | apt |
| ast-grep | 0.51.3 | mise `aqua:ast-grep/ast-grep` (stripped; `sg` alias not installed) | lock digest |
| jq | 1.8.2 | mise `aqua:jqlang/jq` | attestation |
| jaq | 3.2.0 | mise `aqua:01mf02/jaq` | lock digest |
| yq (mikefarah) | 4.54.3 | mise `aqua:mikefarah/yq` | attestation (cosign) |
| sd | 1.1.0 | mise `aqua:chmln/sd` | lock digest |
| scc | 4.1.0 | mise `aqua:boyter/scc` | publisher sums |
| duckdb | 2.0.1 | mise `aqua:duckdb/duckdb` (stripped) | lock digest |
| duckdb extensions excel, sqlite | 2.0.1 | `INSTALL` at build time from extensions.duckdb.org into `/opt/duckdb/extensions` | DuckDB extension signature check |
| sqlite3 | 3.46.1 | apt `sqlite3` | apt |
| git | 2.47.3 | apt `git` | apt |
| gh | 2.106.1 | mise `aqua:cli/cli` | attestation |
| difftastic (`difft`) | 0.72.0 | mise `aqua:Wilfred/difftastic` (stripped) | lock digest |
| shellcheck | 0.12.0 | mise `aqua:koalaman/shellcheck` | lock digest |
| shfmt | 3.15.0 | mise `aqua:mvdan/sh` | lock digest |
| typos | 1.53.0 | mise `aqua:crate-ci/typos` (stripped) | lock digest |
| gitleaks | 8.30.1 | mise `aqua:gitleaks/gitleaks` | publisher sums |
| rtk (rtk-ai, Rust Token Killer) | 1.3.0 | mise `github:rtk-ai/rtk`, `rtk-oss-*` musl asset | publisher sums (`checksums.txt`) |
| just | 1.59.0 | mise `aqua:casey/just` | publisher sums |
| hyperfine | 2.0.0 | mise `aqua:sharkdp/hyperfine` | lock digest |
| watchexec | 2.8.0 | mise `aqua:watchexec/watchexec` | publisher sums (SHA512) |
| curl | 8.14 (trixie) | apt `curl` | apt |
| xh | 0.26.3 | mise `aqua:ducaale/xh` | lock digest |
| coreutils (`timeout`), procps | trixie | apt | apt |
| python3 | 3.13 (trixie) | apt `python3` | apt |
| uv | 0.13.13 | mise `aqua:astral-sh/uv` | attestation |
| mise | 2026.12.5 | GitHub release binary (stripped) | pinned in script (`scripts/install-mise.sh`, from `SHASUMS256.txt`) |
| Node.js (`node`, `npm`, `npx`) | 26.14.0 LTS | mise `core:node` from nodejs.org (stripped) | publisher sums (`SHASUMS256.txt`, cross-checked) |
| ruff | 0.17.6 | mise `aqua:astral-sh/ruff` | attestation |
| base image | trixie-slim | `debian:trixie-slim@sha256:8aa5a7bf...` | registry digest |

## code

| Tool | Version | Source | Checksum |
|---|---|---|---|
| ast-bro | 4.10.0 | `cargo install --locked` in the `rust-build` stage (no Linux release binaries exist), crates.io or `CARGO_INDEX` mirror; stripped | crates.io checksums in the crate's `Cargo.lock` |
| ast-bro model potion-code-16M | pinned revision | downloaded by `ast-bro search` at build time into `/opt/ast-bro/models` | revision and sha256 pinned in ast-bro's code |
| probe | 0.6.0-rc347 | mise `github:probelabs/probe` (upstream publishes only rc tags) | lock digest (upstream also attaches `.sha256` files, not cross-checked) |
| ck | 0.8.1 | mise `github:BeaconBay/ck`, behind a wrapper that sets its model cache | lock digest (upstream also attaches `.sha256` files, not cross-checked) |
| ck model bge-small-en-v1.5 | commit `ea104dac` | `scripts/hf-fetch.sh` (curl) into `/opt/ck-cache` | sha256 per file pinned in the Dockerfile |
| fff-mcp | 0.11.0 | mise `github:dmtrKovalenko/fff` | lock digest |
| tree-sitter CLI | 0.27.2 | mise `aqua:tree-sitter/tree-sitter` | attestation |
| yek | 0.26.0 | mise `github:prooflinedev/yek` | attestation |
| opengrep | 2.1.0 | mise `github:opengrep/opengrep` | attestation |
| mergiraf | 0.20.0 | mise `forgejo:mergiraf/mergiraf` (Codeberg) | lock digest (Codeberg asset digest) |
| universal-ctags | 5.9.20210829 | apt `universal-ctags` | apt |
| Go | 1.27.5 | mise `core:go` from go.dev (only with `go` in `LANGUAGE_SERVERS`) | publisher sums (go.dev) |
| gopls | 0.24.0 | mise `go:golang.org/x/tools/gopls`, built from source | Go checksum database (go.sum) |
| repomix, basedpyright | 1.19.0, 1.39.9 | `npm ci` from `npm/code/package-lock.json` | npm integrity hashes |
| Serena (serena-agent) | 2.1.0 | `uv pip install --require-hashes` from `py/serena.txt` into `/opt/serena` | sha256 per wheel |
| Serena language servers | Serena-pinned | typescript + typescript-language-server installed by Serena at build time; bash-language-server 5.6.0 installed by `scripts/serena-prefetch.sh`; basedpyright, gopls and shellcheck from the image | npm (top-level versions pinned by Serena; their dependencies are not locked) |

## Updating a version

1. Change the version in `mise*.toml`, `npm/*/package.json`, `py/*.in` or the Dockerfile `ARG`.
2. Regenerate the matching lock: `just lock ~/corp-ca.crt` (mise; check that `git diff mise*.lock` shows a new `checksum` for both `linux-arm64` and `linux-x64`), `just npm-lock code`, or `just py-lock`.
3. `just build <target>` and `just verify <target>`, then the same for `amd64`.
