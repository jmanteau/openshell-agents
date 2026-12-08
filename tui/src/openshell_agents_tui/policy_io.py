"""Read and write policy.yaml without losing comments.

ruamel.yaml's round-trip mode keeps comments, anchors and the formatting of
parts we do not touch, so the TUI can edit network rules interactively while
the hand-written commentary in policy.yaml survives.
"""

from __future__ import annotations

import re
from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

VALID_ACCESS = ("read-only", "read-write")
VALID_ENFORCEMENT = ("enforce", "audit")
VALID_PROTOCOLS = ("rest", "graphql")
RULE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class PolicyError(ValueError):
    """Raised for invalid rules or endpoints."""


def _yaml() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    return yaml


def load_policy(path: Path) -> CommentedMap:
    policy = _yaml().load(Path(path).read_text())
    if policy is None:
        raise PolicyError(f"{path} is empty")
    if "network_policies" not in policy or policy["network_policies"] is None:
        policy["network_policies"] = CommentedMap()
    return policy


def save_policy(policy: CommentedMap, path: Path) -> None:
    with Path(path).open("w") as fh:
        _yaml().dump(policy, fh)


def _rules(policy: CommentedMap) -> CommentedMap:
    rules = policy.get("network_policies")
    if rules is None:
        rules = CommentedMap()
        policy["network_policies"] = rules
    return rules


def list_rules(policy: CommentedMap) -> list[dict]:
    """Flat view of the rules for tables: name, binary paths, endpoint summaries."""
    out = []
    for name, rule in _rules(policy).items():
        binaries = [str(b.get("path", "?")) for b in (rule.get("binaries") or [])]
        endpoints = []
        for ep in rule.get("endpoints") or []:
            endpoints.append(
                f"{ep.get('host', '?')}:{ep.get('port', 443)} "
                f"({ep.get('access', 'read-only')})"
            )
        out.append({"name": str(name), "binaries": binaries, "endpoints": endpoints})
    return out


def validate_host(host: str) -> str:
    host = host.strip()
    if not host:
        raise PolicyError("host is required")
    if "://" in host or "/" in host:
        raise PolicyError("host must be a bare hostname, without scheme or path")
    return host


def validate_port(port: object) -> int:
    try:
        n = int(port)
    except (TypeError, ValueError):
        raise PolicyError(f"port must be an integer, got {port!r}") from None
    if not 1 <= n <= 65535:
        raise PolicyError(f"port out of range: {n}")
    return n


def build_endpoint(
    host: str,
    port: object = 443,
    protocol: str = "rest",
    access: str = "read-only",
    enforcement: str = "enforce",
) -> CommentedMap:
    if protocol not in VALID_PROTOCOLS:
        raise PolicyError(f"protocol must be one of {VALID_PROTOCOLS}")
    if access not in VALID_ACCESS:
        raise PolicyError(f"access must be one of {VALID_ACCESS}")
    if enforcement not in VALID_ENFORCEMENT:
        raise PolicyError(f"enforcement must be one of {VALID_ENFORCEMENT}")
    ep = CommentedMap()
    ep["host"] = validate_host(host)
    ep["port"] = validate_port(port)
    ep["protocol"] = protocol
    ep["enforcement"] = enforcement
    ep["access"] = access
    return ep


def add_rule(
    policy: CommentedMap,
    name: str,
    binaries: list[str],
    endpoints: list[CommentedMap],
) -> None:
    name = name.strip()
    if not RULE_NAME_RE.match(name):
        raise PolicyError(
            f"rule name {name!r} invalid: use lowercase letters, digits, '-' and '_'"
        )
    rules = _rules(policy)
    if name in rules:
        raise PolicyError(f"rule {name!r} already exists")
    paths = [b.strip() for b in binaries if b.strip()]
    if not paths:
        raise PolicyError("at least one binary path is required")
    if not endpoints:
        raise PolicyError("at least one endpoint is required")
    rule = CommentedMap()
    rule["endpoints"] = CommentedSeq(endpoints)
    rule["binaries"] = CommentedSeq(
        [CommentedMap({"path": p}) for p in paths]
    )
    rules[name] = rule


def remove_rule(policy: CommentedMap, name: str) -> None:
    rules = _rules(policy)
    if name not in rules:
        raise PolicyError(f"no rule named {name!r}")
    del rules[name]


def add_endpoint(policy: CommentedMap, rule_name: str, endpoint: CommentedMap) -> None:
    rules = _rules(policy)
    if rule_name not in rules:
        raise PolicyError(f"no rule named {rule_name!r}")
    rules[rule_name].setdefault("endpoints", CommentedSeq()).append(endpoint)


def remove_endpoint(policy: CommentedMap, rule_name: str, index: int) -> None:
    rules = _rules(policy)
    if rule_name not in rules:
        raise PolicyError(f"no rule named {rule_name!r}")
    endpoints = rules[rule_name].get("endpoints") or []
    if not 0 <= index < len(endpoints):
        raise PolicyError(f"endpoint index {index} out of range")
    del endpoints[index]