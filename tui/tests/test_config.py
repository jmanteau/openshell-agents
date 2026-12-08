"""Tests for config.yaml loading/saving and derived defaults."""

import pytest

from openshell_agents_tui.config import (
    AgentsConfig,
    ConfigError,
    load_config,
    save_config,
)


def test_defaults_derive_from_agent():
    cfg = AgentsConfig(agent="pi")
    assert cfg.image == "openshell-agents:pi"
    assert cfg.provider == "pi-anthropic"
    assert cfg.providers() == ["pi-anthropic"]

    cfg = AgentsConfig(agent="opencode", github_provider="github")
    assert cfg.providers() == ["opencode-anthropic", "github"]


def test_commands():
    cfg = AgentsConfig(agent="opencode")
    assert cfg.smoke_command() == ["opencode", "run", "reply with OK"]
    assert cfg.interactive_command() == ["opencode"]

    cfg = AgentsConfig(agent="opencode", model="anthropic/claude-sonnet-5-5")
    assert cfg.smoke_command()[:3] == ["opencode", "run", "--model"]

    cfg = AgentsConfig(agent="pi", model="sonnet")
    assert cfg.smoke_command() == ["pi", "-p", "--model", "sonnet", "reply with OK"]
    assert cfg.interactive_command() == ["pi", "--model", "sonnet"]


def test_roundtrip(tmp_path):
    path = tmp_path / "config.yaml"
    cfg = AgentsConfig(agent="pi", sandbox_name="dev", model="sonnet")
    save_config(cfg, path)
    loaded = load_config(path)
    assert loaded.agent == "pi"
    assert loaded.sandbox_name == "dev"
    assert loaded.model == "sonnet"
    assert loaded.image == "openshell-agents:pi"  # persisted on save


def test_unknown_key_rejected(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("agent: opencode\nbogus: 1\n")
    with pytest.raises(ConfigError):
        load_config(path)


def test_bad_values_rejected():
    with pytest.raises(ConfigError):
        AgentsConfig(agent="claude")
    with pytest.raises(ConfigError):
        AgentsConfig(container_engine="nerdctl")