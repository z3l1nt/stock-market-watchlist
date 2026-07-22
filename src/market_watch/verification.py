"""Local source-verification helpers with bounded, safe subprocess execution."""

import json
from collections.abc import Callable, Sequence
from pathlib import Path
import re
import subprocess
from typing import Any

from market_watch.models import Conflict, Evidence


class VerificationError(RuntimeError):
    """Base class for recoverable verification failures."""


class AgentReachLauncherMissing(VerificationError):
    """The saved Agent Reach launcher is unavailable."""


class AgentReachCommandError(VerificationError):
    """Agent Reach returned a non-zero command result."""


class AgentReachTimeout(VerificationError):
    """Agent Reach did not finish within the configured timeout."""


class AgentReachLaunchError(VerificationError):
    """The PowerShell launcher could not be started."""


class AgentReachInvalidResponse(VerificationError):
    """Agent Reach doctor did not return JSON."""


class OpenCliCommandError(VerificationError):
    """OpenCLI returned a non-zero command result."""


class OpenCliTimeout(VerificationError):
    """OpenCLI did not finish within the configured timeout."""


class OpenCliInvalidSymbol(VerificationError):
    """A requested symbol cannot be passed safely to OpenCLI."""


class OpenCliInvalidResponse(VerificationError):
    """OpenCLI returned a response that was not structured JSON."""


class OpenCliExecutableMissing(VerificationError):
    """The isolated OpenCLI executable is unavailable."""


class OpenCliLaunchError(VerificationError):
    """The OpenCLI executable could not be started."""


Runner = Callable[..., subprocess.CompletedProcess[str]]
_SAFE_SYMBOL = re.compile(r"^[A-Z][A-Z0-9.-]{0,14}$")


class Verifier:
    """Compare independent evidence without silently selecting a winner."""

    def compare(self, field: str, evidence: Sequence[Evidence]) -> Conflict | None:
        if len(evidence) < 2 or len({item.value for item in evidence}) == 1:
            return None
        left = evidence[0]
        right = next(item for item in evidence[1:] if item.value != left.value)
        return Conflict(
            field=field,
            left=left,
            right=right,
            adopted_value="No source adopted pending resolution",
            likely_cause="unresolved source difference",
            score_impact=-0.1,
        )


class AgentReachVerifier:
    """Run the user-saved Agent Reach doctor launcher, never a shell command."""

    def __init__(
        self,
        launcher: Path,
        *,
        runner: Runner = subprocess.run,
        timeout_seconds: float = 15.0,
        powershell: str = "powershell.exe",
    ) -> None:
        self.launcher = launcher
        self.runner = runner
        self.timeout_seconds = timeout_seconds
        self.powershell = powershell

    def doctor(self) -> dict[str, Any]:
        if not self.launcher.is_file():
            raise AgentReachLauncherMissing("Agent Reach launcher is missing")
        command = [
            self.powershell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(self.launcher),
            "doctor",
            "--json",
        ]
        try:
            result = self.runner(command, capture_output=True, text=True, encoding="utf-8", timeout=self.timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            raise AgentReachTimeout("Agent Reach doctor timed out") from exc
        except OSError as exc:
            raise AgentReachLaunchError("Agent Reach doctor could not start") from exc
        if result.returncode != 0:
            raise AgentReachCommandError("Agent Reach doctor failed")
        try:
            value = json.loads(result.stdout)
        except (TypeError, json.JSONDecodeError) as exc:
            raise AgentReachInvalidResponse("Agent Reach doctor returned invalid JSON") from exc
        if not isinstance(value, dict):
            raise AgentReachInvalidResponse("Agent Reach doctor returned unexpected JSON")
        return value


class OpenCliYahoo:
    """Query Yahoo through the isolated OpenCLI executable with safe arguments."""

    def __init__(
        self,
        executable: Path,
        *,
        runner: Runner = subprocess.run,
        timeout_seconds: float = 15.0,
    ) -> None:
        self.executable = executable
        self.runner = runner
        self.timeout_seconds = timeout_seconds

    def quote(self, symbol: str) -> dict[str, Any]:
        normalized = symbol.upper()
        if not _SAFE_SYMBOL.fullmatch(normalized):
            raise OpenCliInvalidSymbol("symbol has an unsafe format")
        if not self.executable.is_file():
            raise OpenCliExecutableMissing("isolated OpenCLI executable is missing")
        command = [str(self.executable), "yahoo-finance", "quote", normalized, "-f", "json"]
        try:
            result = self.runner(command, capture_output=True, text=True, encoding="utf-8", timeout=self.timeout_seconds)
        except subprocess.TimeoutExpired as exc:
            raise OpenCliTimeout("OpenCLI Yahoo quote timed out") from exc
        except OSError as exc:
            raise OpenCliLaunchError("OpenCLI Yahoo quote could not start") from exc
        if result.returncode != 0:
            raise OpenCliCommandError("OpenCLI Yahoo quote failed")
        try:
            value = json.loads(result.stdout)
        except (TypeError, json.JSONDecodeError) as exc:
            raise OpenCliInvalidResponse("OpenCLI Yahoo quote returned invalid JSON") from exc
        if not isinstance(value, dict):
            raise OpenCliInvalidResponse("OpenCLI Yahoo quote returned unexpected JSON")
        return value
