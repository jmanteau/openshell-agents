"""openshell-agents TUI: a control panel for the sandbox setup.

Tabs:
  Policy     edit network_policies in policy.yaml (comment-preserving)
  Providers  edit provider profiles in providers/*.yaml
  Image      pick the agent/model and build the image
  Sandbox    live openshell operations (only when the CLI is installed)
  Commands   the exact openshell commands for the current config

Run with:  cd tui && uv run openshell-agents-tui
"""

from __future__ import annotations

import subprocess
from pathlib import Path

from ruamel.yaml.comments import CommentedMap
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Header,
    Input,
    Label,
    RichLog,
    Select,
    Static,
    TabbedContent,
    TabPane,
)

from . import config as config_mod
from . import openshell_cli as cli
from . import policy_io, providers_io
from .config import REPO_ROOT, AgentsConfig

PROVIDERS_DIR = REPO_ROOT / "providers"


# --------------------------------------------------------------------------
# Modals
# --------------------------------------------------------------------------


class AddRuleModal(ModalScreen[dict | None]):
    """Collect the fields for a new network rule."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, default_binary: str = "") -> None:
        super().__init__()
        self.default_binary = default_binary

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Add network rule", id="dialog-title")
            with Vertical(id="dialog-form"):
                yield Input(placeholder="rule name (a-z, 0-9, - and _)", id="rule-name")
                yield Input(
                    placeholder="binary paths, comma separated",
                    value=self.default_binary,
                    id="rule-binaries",
                )
                yield Input(placeholder="host (e.g. pypi.org)", id="rule-host")
                yield Input(placeholder="port", value="443", id="rule-port")
                yield Select.from_values(
                    policy_io.VALID_ACCESS, value="read-only", id="rule-access"
                )
                yield Select.from_values(
                    policy_io.VALID_PROTOCOLS, value="rest", id="rule-protocol"
                )
                yield Select.from_values(
                    policy_io.VALID_ENFORCEMENT, value="enforce", id="rule-enforcement"
                )
            with Horizontal(id="dialog-buttons"):
                yield Button("Add", id="confirm", variant="success")
                yield Button("Cancel", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return
        values = {
            w.id: (w.value if isinstance(w, Select) else w.value)
            for w in self.query("Input, Select")
        }
        self.dismiss(values)

    def action_cancel(self) -> None:
        self.dismiss(None)


class EndpointModal(ModalScreen[dict | None]):
    """Collect the fields for one endpoint (used by the Providers tab)."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Add endpoint", id="dialog-title")
            with Vertical(id="dialog-form"):
                yield Input(placeholder="host (e.g. api.example.com)", id="ep-host")
                yield Input(placeholder="port", value="443", id="ep-port")
                yield Select.from_values(
                    policy_io.VALID_PROTOCOLS, value="rest", id="ep-protocol"
                )
                yield Select.from_values(
                    policy_io.VALID_ACCESS, value="read-only", id="ep-access"
                )
                yield Select.from_values(
                    policy_io.VALID_ENFORCEMENT, value="enforce", id="ep-enforcement"
                )
            with Horizontal(id="dialog-buttons"):
                yield Button("Add", id="confirm", variant="success")
                yield Button("Cancel", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return
        values = {w.id: w.value for w in self.query("Input, Select")}
        self.dismiss(values)

    def action_cancel(self) -> None:
        self.dismiss(None)


class BinariesModal(ModalScreen[list[str] | None]):
    """Replace the binary list of a provider profile."""

    BINDINGS = [Binding("escape", "cancel", "Cancel")]

    def __init__(self, current: list[str]) -> None:
        super().__init__()
        self.current = current

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Label("Binaries (comma separated)", id="dialog-title")
            with Vertical(id="dialog-form"):
                yield Input(
                    placeholder="/usr/local/bin/opencode",
                    value=", ".join(self.current),
                    id="binaries-input",
                )
            with Horizontal(id="dialog-buttons"):
                yield Button("Save", id="confirm", variant="success")
                yield Button("Cancel", id="cancel")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(None)
            return
        self.dismiss(self.query_one("#binaries-input", Input).value)

    def action_cancel(self) -> None:
        self.dismiss(None)


# --------------------------------------------------------------------------
# Tabs
# --------------------------------------------------------------------------


class PolicyTab(Widget):
    """Edit network_policies in policy.yaml."""

    def __init__(self, app: AgentsApp) -> None:
        super().__init__()
        self.agents_app = app
        self.policy: CommentedMap | None = None
        self.rule_names: list[str] = []
        self.dirty = False

    def compose(self) -> ComposeResult:
        yield Static(
            "Network rules (deny-by-default). Filesystem and Landlock settings "
            "are fixed at sandbox creation and are not editable here.",
            id="policy-hint",
        )
        yield DataTable(id="policy-rules", cursor_type="row")
        yield Static("No rule selected.", id="policy-detail")
        with Horizontal(id="policy-buttons"):
            yield Button("Add rule", id="policy-add")
            yield Button("Delete rule", id="policy-delete", variant="error")
            yield Button("Save", id="policy-save", variant="success")
            yield Static("", id="policy-status")

    def on_mount(self) -> None:
        table = self.query_one("#policy-rules", DataTable)
        table.add_columns("Rule", "Binaries", "Endpoints")
        self.reload_policy()

    # -- data ---------------------------------------------------------------

    def reload_policy(self) -> None:
        cfg = self.agents_app.config
        self.policy = policy_io.load_policy(cfg.policy_path)
        self.refresh_table()
        self.set_dirty(False)

    def refresh_table(self) -> None:
        table = self.query_one("#policy-rules", DataTable)
        table.clear()
        self.rule_names = []
        assert self.policy is not None
        for rule in policy_io.list_rules(self.policy):
            table.add_row(
                rule["name"],
                ", ".join(rule["binaries"]) or "-",
                "\n".join(rule["endpoints"]) or "-",
            )
            self.rule_names.append(rule["name"])
        if not self.rule_names:
            table.add_row("(no rules — everything is denied)", "", "")
        self.query_one("#policy-detail", Static).update(
            self._detail_text() if self.rule_names else "No rule selected."
        )

    def _detail_text(self) -> str:
        table = self.query_one("#policy-rules", DataTable)
        row = table.cursor_row
        if row is None or row >= len(self.rule_names):
            return "No rule selected."
        name = self.rule_names[row]
        assert self.policy is not None
        rule = self.policy["network_policies"][name]
        lines = [f"[b]{name}[/b]"]
        for ep in rule.get("endpoints") or []:
            rules_note = " (method/path rules)" if ep.get("rules") else ""
            lines.append(
                f"  {ep.get('host')}:{ep.get('port', 443)} "
                f"{ep.get('protocol', 'rest')} {ep.get('access', 'read-only')} "
                f"{ep.get('enforcement', 'enforce')}{rules_note}"
            )
        for b in rule.get("binaries") or []:
            lines.append(f"  binary: {b.get('path')}")
        return "\n".join(lines)

    def set_dirty(self, dirty: bool) -> None:
        self.dirty = dirty
        status = self.query_one("#policy-status", Static)
        status.update("  unsaved changes — press Save" if dirty else "")

    def save(self) -> None:
        cfg = self.agents_app.config
        assert self.policy is not None
        policy_io.save_policy(self.policy, cfg.policy_path)
        self.set_dirty(False)
        self.query_one("#policy-status", Static).update(
            f"  saved {cfg.policy_path.name}"
        )

    # -- events ---------------------------------------------------------------

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        self.query_one("#policy-detail", Static).update(self._detail_text())

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "policy-add":
            self._add_rule()
        elif event.button.id == "policy-delete":
            self._delete_rule()
        elif event.button.id == "policy-save":
            if self.dirty:
                self.save()

    def _add_rule(self) -> None:
        default_binary = ""
        if self.agents_app.config.agent == "opencode":
            default_binary = "/usr/local/bin/opencode"
        else:
            default_binary = "/usr/local/bin/node"
        self.app.push_screen(
            AddRuleModal(default_binary), callback=self._rule_modal_done
        )

    def _rule_modal_done(self, values: dict | None) -> None:
        if values is None or self.policy is None:
            return
        try:
            endpoint = policy_io.build_endpoint(
                host=values["rule-host"],
                port=values["rule-port"],
                protocol=values["rule-protocol"],
                access=values["rule-access"],
                enforcement=values["rule-enforcement"],
            )
            policy_io.add_rule(
                self.policy,
                name=values["rule-name"],
                binaries=[
                    b for b in str(values["rule-binaries"]).split(",") if b.strip()
                ],
                endpoints=[endpoint],
            )
        except policy_io.PolicyError as exc:
            self.query_one("#policy-status", Static).update(f"  error: {exc}")
            return
        self.refresh_table()
        self.set_dirty(True)

    def _delete_rule(self) -> None:
        table = self.query_one("#policy-rules", DataTable)
        row = table.cursor_row
        status = self.query_one("#policy-status", Static)
        if row is None or row >= len(self.rule_names) or self.policy is None:
            status.update("  select a rule to delete")
            return
        try:
            policy_io.remove_rule(self.policy, self.rule_names[row])
        except policy_io.PolicyError as exc:
            status.update(f"  error: {exc}")
            return
        self.refresh_table()
        self.set_dirty(True)


class ProvidersTab(Widget):
    """Edit provider profiles in providers/."""

    def __init__(self, app: "AgentsApp") -> None:
        super().__init__()
        self.agents_app = app
        self.profile_path: Path | None = None
        self.profile: CommentedMap | None = None
        self.dirty = False

    def compose(self) -> ComposeResult:
        files = providers_io.list_profile_files(PROVIDERS_DIR)
        options = [(p.name, str(p)) for p in files] or [("(none)", "")]
        yield Select(options, value=options[0][1], id="provider-file")
        yield Static("", id="provider-summary")
        yield DataTable(id="provider-endpoints", cursor_type="row")
        with Horizontal(id="provider-buttons"):
            yield Button("Add endpoint", id="provider-add")
            yield Button("Delete endpoint", id="provider-delete", variant="error")
            yield Button("Edit binaries", id="provider-binaries")
            yield Button("Save", id="provider-save", variant="success")
            yield Static("", id="provider-status")

    def on_mount(self) -> None:
        self.query_one("#provider-endpoints", DataTable).add_columns(
            "#", "Host", "Port", "Protocol", "Access", "Enforcement"
        )
        self.load_selected()

    def load_selected(self) -> None:
        path_str = self.query_one("#provider-file", Select).value
        status = self.query_one("#provider-status", Static)
        if not path_str or path_str == "":
            return
        self.profile_path = Path(str(path_str))
        try:
            self.profile = providers_io.load_profile(self.profile_path)
        except Exception as exc:  # malformed YAML
            status.update(f"  error: {exc}")
            return
        summary = providers_io.profile_summary(self.profile)
        self.query_one("#provider-summary", Static).update(
            f"[b]{summary['display_name'] or summary['id']}[/b]\n"
            f"credentials: {'; '.join(summary['credentials']) or '-'}\n"
            f"binaries: {', '.join(summary['binaries']) or '-'}"
        )
        table = self.query_one("#provider-endpoints", DataTable)
        table.clear()
        for i, ep in enumerate(self.profile.get("endpoints") or []):
            table.add_row(
                str(i),
                str(ep.get("host", "?")),
                str(ep.get("port", 443)),
                str(ep.get("protocol", "rest")),
                str(ep.get("access", "read-only")),
                str(ep.get("enforcement", "enforce")),
            )
        self.dirty = False
        status.update("")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "provider-file":
            self.load_selected()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        status = self.query_one("#provider-status", Static)
        if event.button.id == "provider-add":
            self.app.push_screen(EndpointModal(), callback=self._endpoint_done)
        elif event.button.id == "provider-delete":
            table = self.query_one("#provider-endpoints", DataTable)
            row = table.cursor_row
            if row is None or self.profile is None:
                status.update("  select an endpoint to delete")
                return
            try:
                providers_io.remove_endpoint(self.profile, row)
            except providers_io.PolicyError as exc:
                status.update(f"  error: {exc}")
                return
            self.dirty = True
            self.load_selected()
            self.dirty = True
            status.update("  unsaved changes — press Save")
        elif event.button.id == "provider-binaries":
            if self.profile is None:
                return
            current = [str(b) for b in (self.profile.get("binaries") or [])]
            self.app.push_screen(
                BinariesModal(current), callback=self._binaries_done
            )
        elif event.button.id == "provider-save":
            if self.profile is not None and self.profile_path is not None:
                providers_io.save_profile(self.profile, self.profile_path)
                self.dirty = False
                status.update(f"  saved {self.profile_path.name}")

    def _endpoint_done(self, values: dict | None) -> None:
        if values is None or self.profile is None:
            return
        status = self.query_one("#provider-status", Static)
        try:
            providers_io.add_endpoint(
                self.profile,
                host=values["ep-host"],
                port=values["ep-port"],
                protocol=values["ep-protocol"],
                access=values["ep-access"],
                enforcement=values["ep-enforcement"],
            )
        except providers_io.PolicyError as exc:
            status.update(f"  error: {exc}")
            return
        self.load_selected()
        self.dirty = True
        status.update("  unsaved changes — press Save")

    def _binaries_done(self, value: str | None) -> None:
        if value is None or self.profile is None:
            return
        status = self.query_one("#provider-status", Static)
        try:
            providers_io.set_binaries(
                self.profile, [b for b in value.split(",") if b.strip()]
            )
        except providers_io.PolicyError as exc:
            status.update(f"  error: {exc}")
            return
        self.load_selected()
        self.dirty = True
        status.update("  unsaved changes — press Save")


class ImageTab(Widget):
    """Pick the agent/model and build the image."""

    def __init__(self, app: "AgentsApp") -> None:
        super().__init__()
        self.agents_app = app

    def compose(self) -> ComposeResult:
        cfg = self.agents_app.config
        with Vertical(id="image-form"):
            yield Select.from_values(
                config_mod.AGENTS, value=cfg.agent, id="image-agent"
            )
            yield Input(value=cfg.model, placeholder="model (optional)", id="image-model")
            yield Input(value=cfg.image, placeholder="image tag", id="image-image")
            yield Select.from_values(
                config_mod.CONTAINER_ENGINES,
                value=cfg.container_engine,
                id="image-engine",
            )
            yield Button("Build image", id="image-build", variant="success")
        yield RichLog(id="image-log", markup=False, wrap=True)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "image-build":
            agent = str(self.query_one("#image-agent", Select).value)
            model = self.query_one("#image-model", Input).value.strip()
            image = self.query_one("#image-image", Input).value.strip()
            engine = str(self.query_one("#image-engine", Select).value)
            if not image:
                image = f"openshell-agents:{agent}"
            cfg = self.agents_app.config
            cfg.agent, cfg.model, cfg.image, cfg.container_engine = (
                agent,
                model,
                image,
                engine,
            )
            config_mod.save_config(cfg)
            self._build(engine, agent, image)

    @work(thread=True, exclusive=True)
    def _build(self, engine: str, agent: str, image: str) -> None:
        log = self.query_one("#image-log", RichLog)
        cmd = [engine, "build", "--build-arg", f"AGENT={agent}", "-t", image, "."]
        self.call_from_thread(log.write, "$ " + " ".join(cmd))
        try:
            proc = subprocess.run(
                cmd,
                cwd=REPO_ROOT,
                capture_output=True,
                text=True,
                timeout=1800,
            )
        except FileNotFoundError:
            self.call_from_thread(log.write, f"{engine} not found on PATH")
            return
        except subprocess.TimeoutExpired:
            self.call_from_thread(log.write, "build timed out after 30 minutes")
            return
        for stream in (proc.stdout, proc.stderr):
            for line in stream.splitlines():
                self.call_from_thread(log.write, line)
        verdict = "build finished OK" if proc.returncode == 0 else (
            f"build FAILED (exit {proc.returncode})"
        )
        self.call_from_thread(log.write, f"\n{verdict}")


class SandboxTab(Widget):
    """Live openshell operations; disabled when the CLI is not installed."""

    def __init__(self, app: "AgentsApp") -> None:
        super().__init__()
        self.agents_app = app

    def compose(self) -> ComposeResult:
        if not cli.available():
            yield Static(
                "[b]openshell CLI not found on PATH.[/b]\n\n"
                "Install it (see README) to use the live controls. The Commands "
                "tab shows the same commands to run by hand.\n"
                "Config editing (Policy, Providers, Image tabs) works offline.",
                id="sandbox-missing",
            )
            return
        cfg = self.agents_app.config
        with Horizontal(id="sandbox-controls"):
            yield Input(value=cfg.sandbox_name, placeholder="sandbox name",
                        id="sandbox-name")
            yield Button("Refresh", id="sb-refresh")
            yield Button("Create", id="sb-create")
            yield Button("Start", id="sb-start")
            yield Button("Stop", id="sb-stop")
            yield Button("Delete", id="sb-delete", variant="error")
        with Horizontal(id="sandbox-controls2"):
            yield Button("Apply policy", id="sb-policy")
            yield Button("Pending rules", id="sb-pending")
            yield Button("Tail logs", id="sb-logs")
            yield Input(placeholder="chunk id", id="sandbox-chunk")
            yield Button("Approve", id="sb-approve")
            yield Button("Reject", id="sb-reject", variant="error")
        yield RichLog(id="sandbox-log", markup=False, wrap=True)

    def sandbox_name(self) -> str:
        return self.query_one("#sandbox-name", Input).value.strip()

    def log(self, text: str) -> None:
        self.query_one("#sandbox-log", RichLog).write(text)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if not cli.available():
            return
        name = self.sandbox_name()
        btn = event.button.id
        if btn == "sb-refresh":
            self._run(cli.list_sandboxes)
        elif btn == "sb-create":
            self._run(
                lambda: cli.create_sandbox(
                    name=name,
                    image=self.agents_app.config.image,
                    providers=self.agents_app.config.providers(),
                    policy_file=self.agents_app.config.policy_path,
                    command=self.agents_app.config.interactive_command(),
                    detach=True,
                )
            )
        elif btn == "sb-start":
            self._run(lambda: cli.start_sandbox(name))
        elif btn == "sb-stop":
            self._run(lambda: cli.stop_sandbox(name))
        elif btn == "sb-delete":
            self._run(lambda: cli.delete_sandbox(name))
        elif btn == "sb-policy":
            self._run(
                lambda: cli.apply_policy(name, self.agents_app.config.policy_path)
            )
        elif btn == "sb-pending":
            self._run(lambda: cli.pending_rules(name))
        elif btn == "sb-logs":
            self._run(lambda: cli.logs(name))
        elif btn in ("sb-approve", "sb-reject"):
            chunk = self.query_one("#sandbox-chunk", Input).value.strip()
            if not chunk:
                self.log("enter a chunk id first (see 'Pending rules')")
                return
            if btn == "sb-approve":
                self._run(lambda: cli.approve_rule(name, chunk))
            else:
                self._run(lambda: cli.reject_rule(name, chunk))

    @work(thread=True, exclusive=False)
    def _run(self, fn) -> None:
        result = fn()
        self.call_from_thread(self.log, "$ " + " ".join(result.argv))
        self.call_from_thread(self.log, result.output)
        self.call_from_thread(self.log, "")


class CommandsTab(Widget):
    """The exact openshell commands for the current config."""

    def __init__(self, app: "AgentsApp") -> None:
        super().__init__()
        self.agents_app = app

    def compose(self) -> ComposeResult:
        yield RichLog(id="commands-log", markup=False, wrap=True)

    def on_mount(self) -> None:
        self.regenerate()

    def regenerate(self) -> None:
        log = self.query_one("#commands-log", RichLog)
        log.clear()
        log.write(self.build_commands(self.agents_app.config))

    def build_commands(self, cfg: AgentsConfig) -> str:
        engine = cfg.container_engine
        profile_file = f"providers/{cfg.provider}.yaml"
        providers_flags = " ".join(f"--provider {p}" for p in cfg.providers())
        smoke = " ".join(cfg.smoke_command())
        interactive = " ".join(cfg.interactive_command())
        lines = [
            "# Commands for the current config (config.yaml).",
            "# Run them from the repository root.",
            "",
            "# 1. Build the image",
            f"{engine} build --build-arg AGENT={cfg.agent} -t {cfg.image} .",
            "",
            "# 2. Import and lint the provider profile",
            f"openshell profile lint -f {profile_file}",
            f"openshell profile import --global -f {profile_file}",
        ]
        if cfg.github_provider:
            lines += [
                "",
                "# GitHub provider (optional)",
                "openshell profile lint -f providers/github.yaml",
                "openshell profile import --global -f providers/github.yaml",
            ]
        lines += [
            "",
            "# 3. Create the provider (key read from your shell environment,",
            "#    never from the command line)",
            "export ANTHROPIC_API_KEY=sk-ant-...",
            f"openshell provider create --name {cfg.provider} "
            f"--type {cfg.provider} --from-existing",
        ]
        if cfg.github_provider:
            lines += [
                "export GITHUB_TOKEN=github_pat_...",
                f"openshell provider create --name {cfg.github_provider} "
                f"--type {cfg.github_provider} --from-existing",
            ]
        lines += [
            "",
            "# 4. Smoke test (one-shot, then delete)",
            f"openshell sandbox create --name smoke --from {cfg.image} "
            f"{providers_flags} -- {smoke}",
            "openshell sandbox delete smoke",
            "",
            "# 5. Interactive session",
            f"openshell sandbox create --name {cfg.sandbox_name} --from {cfg.image} "
            f"{providers_flags} --policy {cfg.policy_file} -- {interactive}",
            "",
            "# 6. After editing policy.yaml, apply it to a running sandbox",
            f"openshell policy set {cfg.sandbox_name} "
            f"--policy {cfg.policy_file} --wait",
        ]
        return "\n".join(lines)


# --------------------------------------------------------------------------
# App
# --------------------------------------------------------------------------


class AgentsApp(App):
    TITLE = "openshell-agents"
    SUB_TITLE = "OpenShell sandbox control panel"

    CSS = """
    #tabs { height: 1fr; }
    DataTable { height: 1fr; }
    RichLog { height: 1fr; border: round $panel; }
    #policy-hint, #provider-summary {
        height: auto; padding: 0 1; color: $text-muted;
    }
    #policy-detail {
        height: 8; border: round $panel; padding: 0 1;
    }
    #provider-summary { height: auto; }
    Static { margin: 0 1; }
    Button { margin: 0 1 0 0; }
    Input, Select { margin: 0 1 0 0; min-width: 20; }
    #sandbox-controls, #sandbox-controls2 { height: auto; margin: 0 1; }
    #sandbox-missing { border: round $warning; padding: 1 2; margin: 1 2; }
    AddRuleModal, EndpointModal, BinariesModal {
        align: center middle;
    }
    #dialog {
        width: 64; height: auto;
        border: thick $background; background: $panel; padding: 1 2;
    }
    #dialog-title { text-style: bold; margin-bottom: 1; }
    #dialog-form { height: auto; }
    #dialog-buttons { margin-top: 1; height: auto; }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit", priority=True),
    ]

    def __init__(self) -> None:
        super().__init__()
        try:
            self.config = config_mod.load_config()
        except config_mod.ConfigError as exc:
            self.config = AgentsConfig()
            self._config_error = str(exc)
        else:
            self._config_error = ""

    def compose(self) -> ComposeResult:
        yield Header()
        with TabbedContent(id="tabs"):
            with TabPane("Policy", id="tab-policy"):
                yield PolicyTab(self)
            with TabPane("Providers", id="tab-providers"):
                yield ProvidersTab(self)
            with TabPane("Image", id="tab-image"):
                yield ImageTab(self)
            with TabPane("Sandbox", id="tab-sandbox"):
                yield SandboxTab(self)
            with TabPane("Commands", id="tab-commands"):
                yield CommandsTab(self)
        yield Footer()

    def on_mount(self) -> None:
        if self._config_error:
            self.notify(
                f"config.yaml error ({self._config_error}); using defaults",
                severity="error",
                timeout=10,
            )

    def on_tabbed_content_tab_activated(
        self, event: TabbedContent.TabActivated
    ) -> None:
        tabs = self.query_one(TabbedContent)
        if tabs.active == "tab-commands":
            self.query_one(CommandsTab).regenerate()


def main() -> None:
    AgentsApp().run()