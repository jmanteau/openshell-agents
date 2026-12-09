#!/usr/bin/env bash
# Check snippets are single-quoted on purpose: they expand inside the check.
# shellcheck disable=SC2016
# Smoke test for the agent sandbox image. Each check does a small real task
# offline (no network needed), then a pass/fail table is printed.
#
#   verify-tools            # checks for the target this image was built as
#   verify-tools -v         # also print the output of failed checks
#
# Exit status: 0 when every check passes, 1 otherwise.
# The target (core, code, docs-web, full) is read from /etc/agent-tools/target;
# each target runs its own checks plus those of the targets below it.
set -uo pipefail

verbose=0
[[ ${1:-} == -v ]] && verbose=1

target=$(cat /etc/agent-tools/target 2>/dev/null || echo core)
work=$(mktemp -d /tmp/verify.XXXXXX)
trap 'rm -rf "$work"' EXIT
cd "$work" || exit 1

declare -a names results
fails=0

# check <name> <shell snippet>: run the snippet in a subshell (cwd $work,
# 120 s limit); it passes when it exits 0.
check() {
  local name=$1 snippet=$2
  local log="$work/.log.$name"
  if (cd "$work" && timeout 120 bash -euo pipefail -c "$snippet") >"$log" 2>&1; then
    names+=("$name"); results+=(PASS)
  else
    names+=("$name"); results+=(FAIL); fails=$((fails + 1))
    if ((verbose)); then
      echo "--- $name output:" >&2
      tail -n 20 "$log" >&2
    fi
  fi
}

# ---------------------------------------------------------------- fixtures
mkdir -p repo/src repo/docs
cat > repo/src/app.py <<'EOF'
import os


def greet(name):
    print("hello " + name)
    return name


def unused_helper():
    return 42
EOF
cat > repo/src/util.ts <<'EOF'
export function add(a: number, b: number): number {
  return a + b;
}
EOF
cat > repo/docs/notes.md <<'EOF'
# Notes
Teh needle is here.
EOF
cat > repo/config.yaml <<'EOF'
# service settings
name: demo # inline comment
port: 8080
EOF
cat > repo/data.csv <<'EOF'
city,population
Toulouse,504078
Hamburg,1852000
Seville,684234
EOF
(cd repo && git init -q && git -c user.email=t@t -c user.name=t add -A &&
  git -c user.email=t@t -c user.name=t commit -qm init)

# ------------------------------------------------------------------- core
core_checks() {
  check user          '[ "$(id -u)" = 1500 ] && [ "$(id -un)" = agent ]'
  check env           '[ "$PAGER" = cat ] && [ "$GIT_PAGER" = cat ] && [ "$NO_COLOR" = 1 ] && [ "$AI_AGENT" = 1 ]'
  # /sandbox is often a mount that hides the image's AGENTS.md link.
  check agents-md     'grep -q "rg" /etc/agent-tools/AGENT_TOOLS.md
                       grep -q " /sandbox " /proc/mounts || grep -q "rg" /sandbox/AGENTS.md'
  check custom-ca     'sum=$(cat /etc/agent-tools/custom-ca.sha256)
                       if [ "$sum" = none ]; then exit 0; fi
                       certs=(/usr/local/share/ca-certificates/custom/*.crt)
                       [ -f "${certs[0]}" ]
                       f=${certs[0]}
                       grep -qF "$(sed -n 2p "$f")" /etc/ssl/certs/ca-certificates.crt
                       python3 -c "import ssl; c=ssl.create_default_context(); assert c.cert_store_stats()[\"x509_ca\"] > 100"'
  check rg            'rg --json -F needle repo | grep -q "\"type\":\"match\""'
  check fd            '[ "$(fd -e py . repo)" = repo/src/app.py ]'
  check tree          'tree -L 2 repo | grep -q app.py'
  check ast-grep      'ast-grep run -l python -p "def \$F(\$\$\$A): \$\$\$B" --json=compact repo | grep -q greet
                       ast-grep run -l python -p "print(\$X)" -r "logger.info(\$X)" -U repo >/dev/null
                       grep -q "logger.info(\"hello \" + name)" repo/src/app.py'
  check jq            '[ "$(echo "{\"a\":[1,2,3]}" | jq -c ".a | add")" = 6 ]'
  check jaq           '[ "$(jaq -r .port repo/config.yaml)" = 8080 ]'
  check yq            'yq -i ".port = 9090" repo/config.yaml
                       grep -q "^port: 9090" repo/config.yaml && grep -q "# inline comment" repo/config.yaml'
  check sd            'sd "Teh" "The" repo/docs/notes.md && grep -q "The needle" repo/docs/notes.md'
  check scc           'scc --format json repo | jq -e "map(.Name) | index(\"Python\")" >/dev/null'
  check duckdb        'out=$(duckdb -c "SELECT city FROM read_csv(\"repo/data.csv\") ORDER BY population DESC LIMIT 1" | cat)
                       echo "$out"; echo "$out" | grep -q Hamburg; echo "$out" | grep -q "|"'
  check duckdb-ext    'duckdb -c "LOAD excel; LOAD sqlite; SELECT 1" >/dev/null'
  check sqlite3       '[ "$(sqlite3 :memory: "CREATE TABLE t(x); INSERT INTO t VALUES (2),(3); SELECT sum(x) FROM t")" = 5 ]'
  check git           'git -C repo log --oneline | grep -q init'
  check gh            'gh completion -s bash | grep -q _gh'
  check difft         'printf "a = 1\n" > a.py; printf "a = 2\n" > b.py
                       difft --color never a.py b.py | grep -q 2
                       [ -z "$(git config --get core.pager | grep -v cat)" ] && [ -z "$(git config --get diff.external)" ]'
  check shellcheck    'printf "#!/bin/sh\necho \$1\n" > bad.sh; ! shellcheck -f gcc bad.sh >out 2>&1; grep -q SC2086 out'
  check shfmt         'printf "if true;then\necho x;fi\n" > f.sh; ! shfmt -d f.sh >out; grep -q "^+if true; then" out
                       shfmt -w f.sh; grep -q "^if true; then" f.sh'
  check typos         'mkdir t; echo "Teh value is recieved." > t/a.md
                       ! typos --format brief t >out; grep -q "\`Teh\` should be \`The\`" out'
  check gitleaks      'mkdir leak; printf "token = \"ghp_%s\"\n" "R7xKq2mZ9vT4wB8nL3pD6sF1hJ5gY0cA2eWu" > leak/config.txt
                       ! gitleaks dir leak --no-banner --exit-code 1 --report-format json --report-path report.json
                       jq -e "length > 0" report.json'
  check rtk           'rtk gain >out 2>&1; cat out; ! grep -qi "type kit" out
                       rtk --help | grep -qi token'
  check rtk-hooks     'grep -q "rtk" "$HOME/.claude/settings.json" && ls "$HOME/.config/opencode/plugins/" | grep -q rtk'
  check just          'printf "hello:\n\t@echo just-ok\n" > justfile; [ "$(just hello)" = just-ok ]'
  check hyperfine     'hyperfine -N --runs 2 --export-json h.json true >/dev/null; jq -e ".results[0].summary.time_wall_clock.mean > 0" h.json'
  check watchexec     'mkdir w; out="$PWD/wx.out"; timeout 5 watchexec -w w "echo ran > $out" || true; grep -q ran "$out"'
  check curl-xh       'mkdir www; echo served > www/index.html
                       python3 -m http.server 8765 -b 127.0.0.1 -d www >/dev/null 2>&1 & pid=$!
                       for _ in 1 2 3 4 5 6 7 8 9 10; do curl -fs http://127.0.0.1:8765/ >/dev/null && break; sleep 0.3; done
                       curl -fs http://127.0.0.1:8765/ | grep -q served
                       xh --ignore-stdin -b http://127.0.0.1:8765/ | grep -q served
                       kill $pid'
  check timeout-ps    'set +e; timeout 1 sleep 5; rc=$?; set -e; [ $rc = 124 ]; ps -o pid= -p $$ >/dev/null'
  check python-uv     'uv venv -q v && VIRTUAL_ENV=v uv pip list -q --offline >/dev/null
                       [ "$(uv run --offline --no-project python -c "print(6*7)")" = 42 ]'
  check mise          'MISE_OFFLINE=1 mise ls --installed >/dev/null; mise --version | grep -q 2026'
  check node-npm      '[ "$(node -e "console.log(6*7)")" = 42 ]
                       mkdir pkg; echo "{\"name\":\"p\",\"version\":\"1.0.0\"}" > pkg/package.json
                       (cd pkg && npm pack --dry-run --offline >/dev/null 2>&1)'
  check ruff          '! ruff check --output-format concise repo/src/app.py >out; grep -q F401 out'
}

# ------------------------------------------------------------------- code
code_checks() {
  mkdir -p code/svc
  cat > code/svc/app.py <<'EOF2'
def greet(name):
    return "hello " + name


def total(values):
    return sum(values)
EOF2
  check ast-bro-map   'ast-bro map code/svc/app.py | grep -q "def greet(name)"'
  check ast-bro-search 'cd code && ast-bro search "say hello to someone" | grep -q greet'
  check ck            'cd code && ck --sem "function that says hello" --jsonl . 2>/dev/null | jq -e "select(.snippet | test(\"greet\"))" >/dev/null'
  check probe         'probe search greet code --format json 2>/dev/null | jq -e ".results | length > 0" >/dev/null'
  check ctags         'ctags --output-format=json -f - code/svc/app.py | jq -e "select(.name == \"greet\")" >/dev/null'
  check tree-sitter   'mkdir g && cd g
                       echo "module.exports = grammar({ name: \"demo\", rules: { source: \$ => repeat(\"a\") } });" > grammar.js
                       tree-sitter generate && test -s src/parser.c'
  check mergiraf      'mkdir m && cd m && git init -q && git config user.email t@t && git config user.name t
                       printf "def a():\n    return 1\ndef b():\n    return 2\n" > f.py
                       git add f.py && git commit -qm base && git branch other
                       sed -i "s/return 1/return 10/" f.py && git commit -qam a
                       git checkout -q other && sed -i "s/def b():/def b(x):/" f.py && git commit -qam b
                       git checkout -q main && git merge -q --no-edit other
                       grep -q "return 10" f.py && grep -q "def b(x):" f.py && ! grep -q "<<<<<<<" f.py'
  check yek           'yek code/svc/app.py | grep -q "def greet"'
  check repomix       'cd code && repomix --stdout --style plain . | grep -q "def greet"'
  check opengrep      'printf "rules:\n- id: no-print\n  pattern: print(...)\n  message: no print\n  languages: [python]\n  severity: WARNING\n" > rule.yml
                       echo "print(1)" > og.py
                       opengrep scan --config rule.yml --json og.py 2>/dev/null | jq -e "[.results[].check_id] == [\"no-print\"]"'
  check basedpyright  'echo "x: int = \"s\"" > tp.py
                       ! basedpyright --outputjson tp.py > bp.json; jq -e ".summary.errorCount == 1" bp.json'
  if [ -x /usr/local/go/bin/go ]; then
    check go-gopls    'mkdir gm && cd gm && printf "module example.com/m\n\ngo 1.27\n" > go.mod
                       printf "package m\n\nfunc Add(a, b int) int { return a + b }\n" > a.go
                       go build ./... && gopls check a.go'
  fi
  check fff-mcp       'printf "%s\n" "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"initialize\",\"params\":{\"protocolVersion\":\"2025-06-18\",\"capabilities\":{},\"clientInfo\":{\"name\":\"verify\",\"version\":\"1\"}}}" "{\"jsonrpc\":\"2.0\",\"method\":\"notifications/initialized\"}" "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"tools/list\"}" > mcp.in
                       (cd code && (cat ../mcp.in; sleep 5) | timeout 20 fff-mcp > ../mcp.out 2>../mcp.err || true)
                       jq -e "select(.id == 2) | .result.tools | length > 0" mcp.out >/dev/null'
  check serena-ls     'mkdir sp && cd sp && cp ../code/svc/app.py a.py
                       echo "export function add(a: number, b: number): number { return a + b; }" > a.ts
                       printf "#!/bin/bash\nf() { echo hi; }\n" > a.sh
                       langs="--language python_basedpyright --language typescript --language bash"
                       if [ -x /usr/local/go/bin/go ]; then
                         printf "module example.com/p\n\ngo 1.27\n" > go.mod
                         printf "package p\n\nfunc Add(a, b int) int { return a + b }\n" > a.go
                         langs="$langs --language go"
                       fi
                       serena project index . $langs --timeout 60 > out 2>&1; cat out
                       grep -q "Indexed files per language" out'
}

core_checks
case "$target" in
  code | docs-web | full) code_checks ;;
esac
# Later targets append their checks here (docs_web_checks, ...).

# ------------------------------------------------------------------ report
printf '\n%-14s %s\n' TOOL RESULT
printf '%-14s %s\n' -------------- ------
for i in "${!names[@]}"; do
  printf '%-14s %s\n' "${names[$i]}" "${results[$i]}"
done
printf '\ntarget=%s checks=%d failed=%d\n' "$target" "${#names[@]}" "$fails"
((fails == 0))
