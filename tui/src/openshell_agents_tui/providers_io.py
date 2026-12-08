"""Read and write OpenShell provider profiles (providers/*.yaml).

Same comment-preserving round-trip as policy_io, plus the small mutations the
TUI offers: add/remove endpoints and replace the binary list.
"""

from __future__ import annotations

from pathlib import Path

from ruamel.yaml import YAML
from ruamel.yaml.comments import CommentedMap, CommentedSeq

from .policy_io import PolicyError, build_endpoint

VALID_ACCESS = ("read-only", "read-write")


def _yaml() -> YAML:
    yaml = YAML()
    yaml.preserve_quotes = True
    return yaml


def load_profile(path: Path) -> CommentedMap:
    profile = _yaml().load(Path(path).read_text())
    if profile is None:
        raise PolicyError(f"{path} is empty")
    return profile


def save_profile(profile: CommentedMap, path: Path) -> None:
    with Path(path).open("w") as fh:
        _yaml().dump(profile, fh)


def list_profile_files(directory: Path) -> list[Path]:
    return sorted(p for p in Path(directory).glob("*.yaml") if p.is_file())


def profile_summary(profile: CommentedMap) -> dict:
    credentials = [
        f"{c.get('name', '?')} <- {', '.join(c.get('env_vars') or [])}"
        for c in (profile.get("credentials") or [])
    ]
    endpoints = [
        f"{ep.get('host', '?')}:{ep.get('port', 443)} "
        f"({ep.get('access', 'read-only')})"
        for ep in (profile.get("endpoints") or [])
    ]
    binaries = [str(b) for b in (profile.get("binaries") or [])]
    return {
        "id": str(profile.get("id", "?")),
        "display_name": str(profile.get("display_name", "")),
        "credentials": credentials,
        "endpoints": endpoints,
        "binaries": binaries,
    }


def add_endpoint(
    profile: CommentedMap,
    host: str,
    port: object = 443,
    protocol: str = "rest",
    access: str = "read-only",
    enforcement: str = "enforce",
) -> None:
    if access not in VALID_ACCESS:
        raise PolicyError(f"access must be one of {VALID_ACCESS}")
    profile.setdefault("endpoints", CommentedSeq()).append(
        build_endpoint(host, port, protocol, access, enforcement)
    )


def remove_endpoint(profile: CommentedMap, index: int) -> None:
    endpoints = profile.get("endpoints") or []
    if not 0 <= index < len(endpoints):
        raise PolicyError(f"endpoint index {index} out of range")
    del endpoints[index]


def set_binaries(profile: CommentedMap, paths: list[str]) -> None:
    clean = [p.strip() for p in paths if p.strip()]
    if not clean:
        raise PolicyError("a profile needs at least one binary")
    profile["binaries"] = CommentedSeq(clean)