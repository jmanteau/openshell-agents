"""Thin, defensive wrapper around the `openshell` CLI.

The CLI is optional: everything here degrades gracefully when it is not
installed, so the TUI stays usable for editing config offline. Command
helpers return a CommandResult instead of raising, and the TUI shows the
output (or the error) in its log pane.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class CommandResult:
    argv: list[str]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0

    @property
    def output(self) -> str:
        text = self.stdout.strip()
        err = self.stderr.strip()
        if err:
            text = (text + "\n" if text else "") + "[stderr]\n" + err
        return text or "(no output)"


def available() -> bool:
    return shutil.which("openshell") is not None


def run(args: list[str], timeout: int = 120) -> CommandResult:
    argv = ["openshell", *args]
    try:
        proc = subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout
        )
    except FileNotFoundError:
        return CommandResult(argv, 127, "", "openshell CLI not found on PATH")
    except subprocess.TimeoutExpired:
        return CommandResult(argv, 124, "", f"timed out after {timeout}s")
    return CommandResult(argv, proc.returncode, proc.stdout, proc.stderr)


# --- sandbox lifecycle -----------------------------------------------------


def list_sandboxes() -> CommandResult:
    return run(["sandbox", "list"])


def get_sandbox(name: str) -> CommandResult:
    return run(["sandbox", "get", name])


def create_sandbox(
    name: str,
    image: str,
    providers: list[str],
    policy_file: Path | None = None,
    command: list[str] | None = None,
    detach: bool = True,
) -> CommandResult:
    args = ["sandbox", "create", "--name", name, "--from", image]
    for p in providers:
        args += ["--provider", p]
    if policy_file is not None:
        args += ["--policy", str(policy_file)]
    if detach:
        args += ["--detach"]
    if command:
        args += ["--", *command]
    return run(args)


def start_sandbox(name: str) -> CommandResult:
    return run(["sandbox", "start", name])


def stop_sandbox(name: str) -> CommandResult:
    return run(["sandbox", "stop", name])


def delete_sandbox(name: str) -> CommandResult:
    return run(["sandbox", "delete", name])


# --- policy and rules --------------------------------------------------------


def apply_policy(name: str, policy_file: Path) -> CommandResult:
    return run(["policy", "set", name, "--policy", str(policy_file), "--wait"])


def pending_rules(name: str) -> CommandResult:
    return run(["rule", "get", name, "--status", "pending"])


def approve_rule(name: str, chunk_id: str) -> CommandResult:
    return run(["rule", "approve", name, "--chunk-id", chunk_id])


def reject_rule(name: str, chunk_id: str, reason: str = "") -> CommandResult:
    args = ["rule", "reject", name, "--chunk-id", chunk_id]
    if reason:
        args += ["--reason", reason]
    return run(args)


def logs(name: str, since: str = "10m") -> CommandResult:
    return run(["logs", name, "--since", since, "--source", "sandbox"], timeout=60)


# --- providers and profiles ---------------------------------------------------


def list_providers() -> CommandResult:
    return run(["provider", "list"])


def create_provider(name: str, profile_type: str) -> CommandResult:
    return run(
        ["provider", "create", "--name", name, "--type", profile_type,
         "--from-existing"]
    )


def import_profile(path: Path) -> CommandResult:
    return run(["profile", "import", "--global", "-f", str(path)])


def lint_profile(path: Path) -> CommandResult:
    return run(["profile", "lint", "-f", str(path)])