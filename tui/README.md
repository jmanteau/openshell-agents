# openshell-agents TUI

Textual control panel for the repository: edit the sandbox policy and provider
profiles, build the image, run live `openshell` operations, and see the exact
commands for the current config.

## Run

```bash
cd tui
uv run openshell-agents-tui
```

`uv` creates `.venv/` on first run and installs Textual + ruamel.yaml.

Settings live in [`../config.yaml`](../config.yaml) (agent, model, image,
sandbox name, provider, container engine). Override its location with
`OPENSHELL_AGENTS_CONFIG=/path/to/config.yaml`.

## Tabs

| Tab | What it does |
| --- | --- |
| Policy | Add/delete network rules and endpoints in `policy.yaml`; comments survive edits |
| Providers | Edit `providers/*.yaml`: endpoints, binary list |
| Image | Pick agent/model/engine and run `podman build` / `docker build` |
| Sandbox | Live `openshell` ops (list/create/start/stop/delete, apply policy, approve/reject rule proposals). Disabled with a notice when the CLI is not installed |
| Commands | The exact `openshell` commands for the current config, copy-pasteable |

## Tests

```bash
cd tui
uv run pytest
```