# Tools in this sandbox

You are in a non-interactive sandbox. Context is your scarcest resource: pick the tool below that gives the smallest useful output, and cap output with flags or `| head -n 50`.

## Hard rules

- Never run pagers or interactive programs (`less`, `vim`, `top`, `git add -p`, `fzf`). `PAGER=cat` is set.
- Wrap anything that may hang in `timeout`, for example `timeout 60 pytest`.
- Do not use `grep -r` (use `rg`), `find` (use `fd`), or `sed -i` (use `sd`).
- Do not install tools with `curl | sh`. Network access is restricted; most downloads fail.
- `sg` here is the Linux group command, not ast-grep. Always type `ast-grep`.

## Search and navigation

| Job | Use | Compact form |
|---|---|---|
| Text in files | `rg` | `rg -n -F 'literal' src/`, `rg -l pattern` (file names only), `rg -c pattern` (counts), `rg --json` |
| Files by name | `fd` | `fd -e py`, `fd -t f config`, `fd -H` to include hidden files |
| Directory shape | `tree` | `tree -L 2 --gitignore` |
| Code structure (functions, calls) | `ast-grep` | `ast-grep run -l python -p 'def $F($$$A): $$$B' --json=compact` |
| Codebase size by language | `scc` | `scc --format json --no-cocomo` |

`rg` and `fd` skip `.gitignore`d files by default. Add `-uu` only when you must search ignored files.

## Editing

| Job | Use | Example |
|---|---|---|
| Literal or regex replace | `sd` | `sd 'old_name' 'new_name' src/*.py` (`-F` for literal) |
| Structural rewrite | `ast-grep` | `ast-grep run -l python -p 'print($X)' -r 'log($X)' -U src/` |
| YAML / TOML / XML edits (keeps comments) | `yq` | `yq -i '.port = 9090' config.yaml` |

Preview rewrites before applying: run `ast-grep` without `-U` first.

## Data

| Job | Use | Example |
|---|---|---|
| JSON | `jq` | `jq -c '.items[] \| {id, name}' f.json` |
| JSON, YAML, TOML, XML, CSV queries | `jaq` | `jaq -r .port config.yaml` (format from file extension) |
| CSV, Parquet, JSON, Excel, SQLite as SQL | `duckdb` | `duckdb -c "SELECT * FROM 'data.csv' LIMIT 20"` |
| SQLite database | `sqlite3` | `sqlite3 -json db.sqlite 'SELECT ...'` |

Use `duckdb` for any tabular file instead of reading it with `cat`. When piped, it prints compact Markdown tables (at most 1000 rows) and JSON errors. Excel: `SELECT * FROM read_xlsx('f.xlsx')`.

## Git and review

- `git diff --stat` first, then `git diff -- path` for the files that matter.
- `git difft` shows a structural diff (difftastic) for a human-style review; normal `git diff` stays plain text, so parse that one.
- `gh` works only if the network policy allows GitHub: `gh pr view 12 --json title,body`, `gh issue list --json number,title --limit 20`.

## Quality checks

| Job | Use | Example |
|---|---|---|
| Python lint / format | `ruff` | `ruff check --output-format concise .`, `ruff format .` |
| Shell lint / format | `shellcheck`, `shfmt` | `shellcheck -f gcc script.sh`, `shfmt -d script.sh` |
| Spelling in code | `typos` | `typos --format brief` |
| Secrets | `gitleaks` | `gitleaks dir . --no-banner --report-format json --report-path /tmp/leaks.json` |

## Output compression: rtk

`rtk` wraps common commands and shortens their output. Prefer `rtk git status`, `rtk git log`, `rtk ls`, `rtk pytest`, `rtk cargo test`. For Claude Code and OpenCode a hook already rewrites commands through rtk. `rtk gain` shows the tokens saved.

## Running things

| Job | Use | Example |
|---|---|---|
| Project tasks | `just` | `just --list`, then `just test` |
| Python | `uv` | `uv run pytest -q`, `uv run --with requests script.py`; Python downloads are disabled, the system `python3` is used |
| Node.js | `node`, `npm`, `npx` | `npm test --silent` |
| Other runtimes | `mise` | `mise exec go@1.25 -- go version` (needs network) |
| Benchmark | `hyperfine` | `hyperfine -N --runs 5 --export-json /tmp/b.json 'cmd'` |
| Rerun on change | `watchexec` | only with `timeout`: `timeout 120 watchexec -e py -- pytest -q` |
| HTTP | `curl`, `xh` | `curl -fsS url`, `xh -b url` (body only) |
| Processes | `ps`, `timeout`, `pkill` | `ps -eo pid,etime,cmd` |

## Code intelligence (images built as `code`, `docs-web` or `full`)

Check with `cat /etc/agent-tools/target`. Pick by question:

| Question | Use | Compact form |
|---|---|---|
| What is in this file / directory? | `ast-bro` | `ast-bro map src/app.py` (signatures, no bodies), `ast-bro digest src/` |
| Show one function or class | `ast-bro` | `ast-bro show src/ ClassName.method` |
| Who calls X / what breaks if X changes? | `ast-bro` | `ast-bro callers X`, `ast-bro impact X` |
| Find code by meaning, not exact words | `ast-bro`, `ck` | `ast-bro search "where are tokens refreshed"`, `ck --sem "retry with backoff" --jsonl --topk 5 .` |
| Extract whole code blocks around a match | `probe` | `probe search "parse config" src --format json --max-results 5` |
| Symbol list for a file (tags) | `ctags` | `ctags --output-format=json -f - file.py` |
| Type errors (Python) | `basedpyright` | `basedpyright --outputjson src/` |
| Security issues | `opengrep` | `opengrep scan --config rules.yml --json src/` (always pass a local `--config`; the default fetches rules from the internet) |
| Pack a repo for a planner model | `repomix`, `yek` | `repomix --stdout --style plain --compress src/`, `yek src/` |

Rules:

- Use `ast-bro map` before reading a whole file; read only the functions you need.
- `ast-bro search` and `ck` build an index in the project on first use (`.ast-bro/`, `.ck/`); both work offline.
- Go: `go build ./...`, `go test ./...`, `gopls check file.go`. Modules not already in the project cannot be downloaded unless the network policy allows it.
- Merges: git uses `mergiraf` automatically for supported languages, so many conflicts resolve themselves. Check `git diff` after a merge.
- MCP servers for long-running agents: `serena start-mcp-server` (LSP-backed symbol navigation and editing; Python, TypeScript, Bash, Go) and `fff-mcp` (fast fuzzy file search). Do not start them from a one-off shell command.

## Where things are

- This file: `/etc/agent-tools/AGENT_TOOLS.md` (linked as `/sandbox/AGENTS.md`).
- Writable: `/sandbox` (projects) and `/tmp`. Caches live in `/tmp/cache`.
- Image target: `cat /etc/agent-tools/target`. Self-test: `verify-tools`.
