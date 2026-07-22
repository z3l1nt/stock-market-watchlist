from datetime import UTC, date, datetime
from pathlib import Path
import subprocess

import pytest

from market_watch.config import Settings
from market_watch.models import Evidence
from market_watch.providers.alpha import AlphaBudget, AlphaBudgetExceeded, check_alpha_response
from market_watch.verification import (
    AgentReachCommandError,
    AgentReachInvalidResponse,
    AgentReachLaunchError,
    AgentReachLauncherMissing,
    AgentReachTimeout,
    AgentReachVerifier,
    OpenCliCommandError,
    OpenCliInvalidResponse,
    OpenCliInvalidSymbol,
    OpenCliExecutableMissing,
    OpenCliLaunchError,
    OpenCliTimeout,
    OpenCliYahoo,
    Verifier,
)


def test_alpha_budget_enforces_daily_limit_and_monotonic_interval() -> None:
    moments = iter([10.0, 15.0, 21.0])
    budget = AlphaBudget(
        daily_limit=2,
        min_interval_seconds=10,
        clock=lambda: next(moments),
        today=lambda: date(2026, 7, 18),
    )

    budget.reserve()
    with pytest.raises(AlphaBudgetExceeded, match="minimum interval"):
        budget.reserve()
    budget.reserve()
    with pytest.raises(AlphaBudgetExceeded, match="daily limit"):
        budget.reserve()


def test_alpha_budget_defaults_to_provider_interval_and_rejects_limit_above_25() -> None:
    moments = iter([10.0, 10.5])
    budget = AlphaBudget(clock=lambda: next(moments), today=lambda: date(2026, 7, 18))

    assert budget.daily_limit == 25
    assert budget.min_interval_seconds == 1.0
    budget.reserve()
    with pytest.raises(AlphaBudgetExceeded, match="minimum interval"):
        budget.reserve()
    with pytest.raises(ValueError, match="25"):
        AlphaBudget(daily_limit=26)


def test_alpha_budget_uses_settings_defaults_and_allows_lower_test_limits() -> None:
    budget = AlphaBudget.from_settings(Settings(alpha_daily_budget=3))

    assert budget.daily_limit == 3
    assert budget.min_interval_seconds == 1.0
    assert AlphaBudget(daily_limit=1, min_interval_seconds=0).daily_limit == 1


def test_alpha_budget_resets_its_usage_on_a_new_day() -> None:
    days = iter([date(2026, 7, 18), date(2026, 7, 19)])
    budget = AlphaBudget(daily_limit=1, clock=lambda: 1.0, today=lambda: next(days))

    budget.reserve()
    budget.reserve()


def test_alpha_rate_limit_response_does_not_expose_provider_detail() -> None:
    with pytest.raises(AlphaBudgetExceeded) as caught:
        check_alpha_response({"Note": "limit hit; key=not-for-logs"})

    assert "not-for-logs" not in str(caught.value)


def _evidence(value: str, source: str) -> Evidence:
    return Evidence(
        claim="close",
        value=value,
        source=source,
        observed_at=datetime(2026, 7, 18, tzinfo=UTC),
        backend="test",
    )


def test_verifier_returns_no_conflict_for_fewer_than_two_or_equal_values() -> None:
    verifier = Verifier()

    assert verifier.compare("close", [_evidence("100", "one")]) is None
    assert verifier.compare("close", [_evidence("100", "one"), _evidence("100", "two")]) is None


def test_verifier_returns_negative_conflict_for_unresolved_difference() -> None:
    conflict = Verifier().compare("close", [_evidence("100", "one"), _evidence("101", "two")])

    assert conflict is not None
    assert conflict.field == "close"
    assert conflict.adopted_value == "No source adopted pending resolution"
    assert conflict.score_impact < 0


def test_verifier_uses_the_first_real_difference_when_values_repeat() -> None:
    conflict = Verifier().compare(
        "close",
        [
            _evidence("100", "source one"),
            _evidence("100", "source two"),
            _evidence("101", "source three"),
        ],
    )

    assert conflict is not None
    assert (conflict.left.value, conflict.left.source) == ("100", "source one")
    assert (conflict.right.value, conflict.right.source) == ("101", "source three")


def test_agent_reach_doctor_requires_launcher_and_parses_json(tmp_path: Path) -> None:
    missing = AgentReachVerifier(tmp_path / "missing.ps1")
    with pytest.raises(AgentReachLauncherMissing):
        missing.doctor()

    launcher = tmp_path / "agent-reach.ps1"
    launcher.touch()
    calls: list[tuple[str, ...]] = []

    def run(command: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(tuple(command))
        return subprocess.CompletedProcess(command, 0, '{"opencli": "ok"}', "")

    result = AgentReachVerifier(launcher, runner=run).doctor()

    assert result == {"opencli": "ok"}
    assert calls[0][-2:] == ("doctor", "--json")


@pytest.mark.parametrize(
    ("result", "error"),
    [
        (subprocess.CompletedProcess(["powershell"], 0, "not-json", ""), AgentReachInvalidResponse),
        (subprocess.CompletedProcess(["powershell"], 1, "", "failed"), AgentReachCommandError),
    ],
)
def test_agent_reach_doctor_maps_invalid_results_to_named_errors(
    tmp_path: Path, result: subprocess.CompletedProcess[str], error: type[Exception]
) -> None:
    launcher = tmp_path / "agent-reach.ps1"
    launcher.touch()

    with pytest.raises(error):
        AgentReachVerifier(launcher, runner=lambda *_args, **_kwargs: result).doctor()


def test_agent_reach_doctor_maps_timeout_to_named_error(tmp_path: Path) -> None:
    launcher = tmp_path / "agent-reach.ps1"
    launcher.touch()

    def timeout(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired("powershell", 15)

    with pytest.raises(AgentReachTimeout):
        AgentReachVerifier(launcher, runner=timeout).doctor()


def test_agent_reach_doctor_maps_os_launch_error_to_named_error(tmp_path: Path) -> None:
    launcher = tmp_path / "agent-reach.ps1"
    launcher.touch()

    def unavailable(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError("powershell unavailable")

    with pytest.raises(AgentReachLaunchError) as caught:
        AgentReachVerifier(launcher, runner=unavailable).doctor()

    assert "powershell unavailable" not in str(caught.value)


def test_opencli_quote_validates_symbol_and_parses_utf8_json(tmp_path: Path) -> None:
    command = tmp_path / "opencli.cmd"
    command.touch()
    calls: list[tuple[str, ...]] = []

    def run(args: list[str], **_kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append(tuple(args))
        return subprocess.CompletedProcess(
            args,
            0,
            '{"symbol":"AAPL","regularMarketPrice":212.45,"currency":"USD","name":"美股"}',
            "",
        )

    quote = OpenCliYahoo(command, runner=run).quote("aapl")

    assert quote == {
        "symbol": "AAPL",
        "regularMarketPrice": 212.45,
        "currency": "USD",
        "name": "美股",
    }
    assert calls == [(str(command), "yahoo-finance", "quote", "AAPL", "-f", "json")]
    with pytest.raises(OpenCliInvalidSymbol):
        OpenCliYahoo(command, runner=run).quote("AAPL; rm -rf /")


def test_opencli_quote_requires_isolated_executable_file(tmp_path: Path) -> None:
    with pytest.raises(OpenCliExecutableMissing):
        OpenCliYahoo(tmp_path / "opencli.cmd").quote("AAPL")


@pytest.mark.parametrize(
    ("result", "error"),
    [
        (subprocess.CompletedProcess(["opencli"], 1, "", "failed"), OpenCliCommandError),
        (subprocess.CompletedProcess(["opencli"], 0, "not-json", ""), OpenCliInvalidResponse),
    ],
)
def test_opencli_quote_maps_command_failure_to_named_error(
    tmp_path: Path, result: subprocess.CompletedProcess[str], error: type[Exception]
) -> None:
    command = tmp_path / "opencli.cmd"
    command.touch()

    with pytest.raises(error):
        OpenCliYahoo(command, runner=lambda *_args, **_kwargs: result).quote("AAPL")


def test_opencli_quote_maps_timeout_to_named_error(tmp_path: Path) -> None:
    command = tmp_path / "opencli.cmd"
    command.touch()

    def timeout(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise subprocess.TimeoutExpired("opencli", 15)

    with pytest.raises(OpenCliTimeout):
        OpenCliYahoo(command, runner=timeout).quote("AAPL")


def test_opencli_quote_maps_os_launch_error_to_named_error(tmp_path: Path) -> None:
    command = tmp_path / "opencli.cmd"
    command.touch()

    def unavailable(*_args: object, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        raise OSError("opencli unavailable")

    with pytest.raises(OpenCliLaunchError) as caught:
        OpenCliYahoo(command, runner=unavailable).quote("AAPL")

    assert "opencli unavailable" not in str(caught.value)
