#!/bin/sh
# Configure Serena for the sandbox and pre-install its language servers.
# Runs as user `agent` during the image build (network available):
#
#   serena-prefetch.sh "python typescript bash go"
#
# - python:     basedpyright from /opt/npm-code (ls_path), preferred over the
#               default pyright, which Serena would fetch with uvx at runtime
# - typescript: Serena installs typescript + typescript-language-server with
#               npm into ~/.serena/language_servers (it needs its own copy to pin tsserver
#               for untrusted projects)
# - bash:       Serena installs bash-language-server (npm) into ~/.serena/language_servers;
#               the image's own ShellCheck is linked where Serena looks
# - go:         gopls and go from the image (PATH)
set -eu

languages=$1
project=/tmp/serena-prefetch
serena_home=${SERENA_HOME:-$HOME/.serena}
config=$serena_home/serena_config.yml

mkdir -p "$project"
cd "$project"
args=""
for lang in $languages; do
  case "$lang" in
    python)
      printf 'def greet(name):\n    return "hello " + name\n' > a.py
      args="$args --language python_basedpyright" ;;
    typescript)
      printf 'export function add(a: number, b: number): number {\n  return a + b;\n}\n' > a.ts
      args="$args --language typescript" ;;
    bash)
      # shellcheck disable=SC2016 # literal $1 in the generated script
      printf '#!/bin/bash\ngreet() { echo "hello $1"; }\n' > a.sh
      # Serena downloads shellcheck 0.10.0 unless this file exists; reuse the
      # image's shellcheck (its download also fails behind a CA that Python
      # 3.13's strict X.509 checks reject).
      # Serena's own npm step recreates bash-lsp/ (dropping the link), so
      # install bash-language-server there first, at Serena's pinned version.
      bash_ls_dir=$serena_home/language_servers/static/BashLanguageServer/bash-lsp
      mkdir -p "$bash_ls_dir/shellcheck/shellcheck-v0.10.0"
      (cd "$bash_ls_dir" && npm install --prefix ./ --no-audit --no-fund bash-language-server@5.6.0)
      ln -sf /usr/local/bin/shellcheck "$bash_ls_dir/shellcheck/shellcheck-v0.10.0/shellcheck"
      args="$args --language bash" ;;
    go)
      printf 'module example.com/p\n\ngo 1.27\n' > go.mod
      printf 'package p\n\nfunc Add(a, b int) int { return a + b }\n' > a.go
      args="$args --language go" ;;
    *) echo "serena-prefetch: unknown language server '$lang'" >&2; exit 1 ;;
  esac
done

# First call writes the default ~/.serena/serena_config.yml.
# shellcheck disable=SC2086 # $args is a deliberate word list
serena project create "$project" $args --name prefetch
test -f "$config"

# Headless defaults: no dashboard, no GUI; basedpyright for Python.
yq -i '
  .web_dashboard = false |
  .web_dashboard_open_on_launch = false |
  .gui_log_window = false |
  .ls_specific_settings.python_basedpyright.ls_path = "/usr/local/bin/basedpyright-langserver" |
  .ls_priorities.python_basedpyright = 3
' "$config"

serena project index "$project" --timeout 120

# Keep the installed language servers, drop the dummy project and its
# registration.
serena project remove prefetch 2>/dev/null || yq -i 'del(.projects[] | select(. == "*serena-prefetch*"))' "$config"
rm -rf "$project"
ls "$serena_home/language_servers/static" 2>/dev/null || true
