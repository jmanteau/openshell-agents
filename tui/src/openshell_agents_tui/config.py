"""Repo-level settings (config.yaml) shared by the TUI and the commands it prints."""

from __future__ import annotations

import os
from dataclasses import dataclass, fields
from pathlib import Path

from ruamel.yaml import YAML

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_ENV_VAR = "OPENSHELL_AGENTS_CONFIG"

AGENTS = ("opencode", "pi")
CONTAINER_ENGINES = ("podman", "docker")


class ConfigError(ValueError):
    """Raised when config.yaml is missing or invalid."""


@dataclass
class AgentsConfig:
    agent: str = "opencode"
    model: str = ""
    image: str = ""
    sandbox_name: str = "agents-dev"
    provider: str = ""
    github_provider: str = ""
    policy_file: str = "policy.yaml"
    container_engine: str = "podman"

    def __post_init__(self) -> None:
        if self.agent not in AGENTS:
            raise ConfigError(f"agent must be one of {AGENTS}, got {self.agent!r}")
        if self.container_engine not in CONTAINER_ENGINES:
            raise ConfigError(
                f"container_engine must be one of {CONTAINER_ENGINES}, "
                f"got {self.container_engine!r}"
            )
        if not self.image:
            self.image = f"openshell-agents:{self.agent}"
        if not self.provider:
            self.provider = f"{self.agent}-anthropic"

    @property
    def policy_path(self) -> Path:
        p = Path(self.policy_file)
        return p if p.is_absolute() else REPO_ROOT / p

    def providers(self) -> list[str]:
        out = [self.provider]
        if self.github_provider:
            out.append(self.github_provider)
        return out

    def interactive_command(self) -> list[str]:
        """Command the sandbox runs for an interactive session."""
        cmd = [self.agent]
        if self.model and self.agent == "pi":
            # Pi takes --model; OpenCode picks the model in its own UI.
            cmd += ["--model", self.model]
        return cmd

    def smoke_command(self) -> list[str]:
        """One-shot command for the smoke test."""
        if self.agent == "opencode":
            cmd = ["opencode", "run"]
            if self.model:
                cmd += ["--model", self.model]
            cmd += ["reply with OK"]
        else:
            cmd = ["pi", "-p"]
            if self.model:
                cmd += ["--model", self.model]
            cmd += ["reply with OK"]
        return cmd


def _yaml() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    return yaml


def config_path() -> Path:
    env = os.environ.get(CONFIG_ENV_VAR)
    return Path(env) if env else REPO_ROOT / "config.yaml"


def load_config(path: Path | None = None) -> AgentsConfig:
    path = path or config_path()
    if not path.exists():
        return AgentsConfig()
    data = _yaml().load(path.read_text()) or {}
    known = {f.name for f in fields(AgentsConfig)}
    unknown = set(data) - known
    if unknown:
        raise ConfigError(
            f"unknown keys in {path}: {', '.join(sorted(unknown))}"
        )
    return AgentsConfig(**data)


def save_config(cfg: AgentsConfig, path: Path | None = None) -> None:
    """Write config back, keeping comments on keys that already existed."""
    path = path or config_path()
    yaml = _yaml()
    data = yaml.load(path.read_text()) if path.exists() else None
    if data is None:
        from ruamel.yaml.comments import CommentedMap

        data = CommentedMap()
    for f in fields(AgentsConfig):
        data[f.name] = getattr(cfg, f.name)
    with path.open("w") as fh:
        yaml.dump(data, fh)