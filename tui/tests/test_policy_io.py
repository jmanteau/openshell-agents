"""Round-trip tests for policy.yaml editing (comment preservation included)."""

from pathlib import Path

import pytest

from openshell_agents_tui import policy_io
from openshell_agents_tui.config import REPO_ROOT

POLICY = REPO_ROOT / "policy.yaml"


def test_load_repo_policy():
    policy = policy_io.load_policy(POLICY)
    assert policy["version"] == 1
    # The shipped file has an empty network_policies (`{}` placeholder).
    assert not policy["network_policies"]


def test_add_and_remove_rule_roundtrip(tmp_path):
    policy = policy_io.load_policy(POLICY)
    endpoint = policy_io.build_endpoint("pypi.org", 443, "rest", "read-only")
    policy_io.add_rule(policy, "pypi", ["/usr/local/bin/opencode"], [endpoint])

    out = tmp_path / "policy.yaml"
    policy_io.save_policy(policy, out)

    reloaded = policy_io.load_policy(out)
    rules = policy_io.list_rules(reloaded)
    assert len(rules) == 1
    assert rules[0]["name"] == "pypi"
    assert rules[0]["binaries"] == ["/usr/local/bin/opencode"]
    assert rules[0]["endpoints"] == ["pypi.org:443 (read-only)"]

    policy_io.remove_rule(reloaded, "pypi")
    assert policy_io.list_rules(reloaded) == []


def test_comments_survive_edits(tmp_path):
    policy = policy_io.load_policy(POLICY)
    endpoint = policy_io.build_endpoint("pypi.org")
    policy_io.add_rule(policy, "pypi", ["/usr/local/bin/opencode"], [endpoint])

    out = tmp_path / "policy.yaml"
    policy_io.save_policy(policy, out)
    text = out.read_text()
    # Hand-written commentary from the shipped policy.yaml must survive.
    assert "denied" in text
    assert "landlock" in text
    assert "pypi" in text


def test_duplicate_rule_rejected():
    policy = policy_io.load_policy(POLICY)
    endpoint = policy_io.build_endpoint("pypi.org")
    policy_io.add_rule(policy, "pypi", ["/usr/local/bin/opencode"], [endpoint])
    with pytest.raises(policy_io.PolicyError):
        policy_io.add_rule(policy, "pypi", ["/usr/local/bin/opencode"], [endpoint])


def test_invalid_rule_name_rejected():
    policy = policy_io.load_policy(POLICY)
    with pytest.raises(policy_io.PolicyError):
        policy_io.add_rule(policy, "Bad Name!", ["/usr/local/bin/opencode"], [])


def test_invalid_endpoints_rejected():
    with pytest.raises(policy_io.PolicyError):
        policy_io.build_endpoint("https://example.com")  # scheme not allowed
    with pytest.raises(policy_io.PolicyError):
        policy_io.build_endpoint("example.com", port="abc")
    with pytest.raises(policy_io.PolicyError):
        policy_io.build_endpoint("example.com", access="write-only")
    with pytest.raises(policy_io.PolicyError):
        policy_io.build_endpoint("example.com", enforcement="maybe")


def test_add_and_remove_endpoint(tmp_path):
    policy = policy_io.load_policy(POLICY)
    policy_io.add_rule(
        policy,
        "docs",
        ["/usr/local/bin/opencode"],
        [policy_io.build_endpoint("docs.python.org")],
    )
    policy_io.add_endpoint(policy, "docs", policy_io.build_endpoint("pypi.org"))
    rules = policy_io.list_rules(policy)
    assert len(rules[0]["endpoints"]) == 2
    policy_io.remove_endpoint(policy, "docs", 0)
    rules = policy_io.list_rules(policy)
    assert rules[0]["endpoints"] == ["pypi.org:443 (read-only)"]