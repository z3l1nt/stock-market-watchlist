import json
import os
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest
from typer.testing import CliRunner

from market_watch.cli import PreparedReportError, RuntimeProviders, app
from market_watch.config import Settings
from market_watch.models import (
    CandidateScore,
    Conflict,
    DailyReport,
    Evidence,
    HorizonView,
    MarketSnapshot,
    StockResearch,
)
from market_watch.pipeline import ReportOutputError, run_daily, validate_report_output


NOW = datetime(2026, 7, 18, 12, 30, tzinfo=timezone.utc)
PUBLICATION_NOW = datetime(2026, 7, 17, 12, 0, tzinfo=timezone.utc)
RUNNER = CliRunner()


def _report(*, regime: str = "neutral") -> DailyReport:
    return DailyReport(
        generated_at=NOW,
        market=MarketSnapshot(
            generated_at=NOW,
            regime=regime,
            risk_score=50,
            metrics={"VIX": 18.0},
            evidence=[],
        ),
        top_candidates=[],
        focus=[],
        watchlist=[],
    )


def _write_report(path: Path, *, regime: str = "neutral") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_report(regime=regime).model_dump_json(), encoding="utf-8")
    return path


def _publication_evidence(symbol: str) -> Evidence:
    return Evidence(
        claim=f"{symbol} verified fact",
        value="100",
        source="primary fixture",
        url=f"https://example.test/{symbol}",
        observed_at=PUBLICATION_NOW - timedelta(minutes=10),
        retrieved_at=PUBLICATION_NOW - timedelta(minutes=5),
        backend="fixture-backend",
    )


def _publication_stock(
    symbol: str,
    *,
    score_symbol: str | None = None,
    vetoed: bool = False,
) -> StockResearch:
    score = CandidateScore(
        symbol=score_symbol or symbol,
        quant=45,
        research=30,
        confidence=0.8,
        vetoed=vetoed,
        veto_reason="unresolved conflict" if vetoed else None,
    )
    horizons = [
        HorizonView(
            horizon=horizon,
            positives=["verified positive"],
            counterevidence=["verified counterevidence"],
            risks=["verified risk"],
            invalidation=["verified invalidation"],
            key_observations=["verified observation"],
            confidence=0.8,
        )
        for horizon in ("short", "medium", "long")
    ]
    return StockResearch(
        symbol=symbol,
        score=score,
        horizons=horizons,
        evidence=[_publication_evidence(symbol)],
    )


def _publication_report() -> DailyReport:
    focus = [_publication_stock("FOCUS")]
    watchlist = [_publication_stock(symbol) for symbol in Settings().watchlist]
    return DailyReport(
        generated_at=PUBLICATION_NOW,
        report_date=PUBLICATION_NOW.date(),
        market=MarketSnapshot(
            generated_at=PUBLICATION_NOW - timedelta(minutes=5),
            regime="neutral",
            risk_score=50,
            metrics={"VIX": 18.0},
            evidence=[_publication_evidence("MARKET")],
        ),
        top_candidates=[focus[0].score],
        focus=focus,
        watchlist=watchlist,
    )


def _publication_conflict() -> Conflict:
    return Conflict(
        field="close",
        left=_publication_evidence("LEFT"),
        right=_publication_evidence("RIGHT").model_copy(update={"value": "101"}),
        adopted_value="Use the primary session-close convention",
        likely_cause="fixture timestamp mismatch",
        score_impact=-1,
    )


class StaticProviders:
    def __init__(self, report: DailyReport | None = None) -> None:
        self.report = report or _report()

    def build_report_data(self) -> DailyReport:
        return self.report


class FailingProviders:
    def __init__(self, reason: str) -> None:
        self.reason = reason

    def build_report_data(self) -> DailyReport:
        raise RuntimeError(self.reason)


def test_runtime_provider_loads_validated_prepared_report(tmp_path: Path) -> None:
    source = _write_report(tmp_path / "daily_report.json", regime="cautious")

    report = RuntimeProviders(source).build_report_data()

    assert report.market.regime == "cautious"


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        (None, "is missing"),
        ("{not-json", "malformed JSON"),
        (json.dumps({"market": {}}), "does not match the DailyReport contract"),
    ],
)
def test_runtime_provider_refuses_missing_or_malformed_data_clearly(
    tmp_path: Path, contents: str | None, message: str
) -> None:
    source = tmp_path / "daily_report.json"
    if contents is not None:
        source.write_text(contents, encoding="utf-8")

    with pytest.raises(PreparedReportError, match=message):
        RuntimeProviders(source).build_report_data()


def test_runtime_provider_refuses_secret_bearing_json_without_echoing_secret(
    tmp_path: Path,
) -> None:
    source = tmp_path / "daily_report.json"
    payload = _report().model_dump(mode="json")
    payload["provider_api_key"] = "do-not-leak-this-value"
    source.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(PreparedReportError) as raised:
        RuntimeProviders(source).build_report_data()

    assert "sensitive" in str(raised.value)
    assert "do-not-leak-this-value" not in str(raised.value)


def test_runtime_provider_refuses_camel_case_secret_in_allowed_field_without_echo(
    tmp_path: Path,
) -> None:
    sentinel = "synthetic-client-value"
    source = tmp_path / "daily_report.json"
    payload = _report().model_dump(mode="json")
    payload["market"]["metrics"]["accessToken"] = sentinel
    assert DailyReport.model_validate(payload).market.metrics["accessToken"] == sentinel
    source.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(PreparedReportError) as raised:
        RuntimeProviders(source).build_report_data()

    assert "sensitive" in str(raised.value)
    assert sentinel not in str(raised.value)


def test_runtime_provider_refuses_invalid_utf8_clearly(tmp_path: Path) -> None:
    source = tmp_path / "daily_report.json"
    source.write_bytes(b"\xff\xfe")

    with pytest.raises(PreparedReportError, match="could not be read"):
        RuntimeProviders(source).build_report_data()


def test_pipeline_renders_success_to_requested_date_and_timezone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_now = datetime.fromisoformat("2026-07-17T09:15:00-03:00")
    monkeypatch.setattr("market_watch.pipeline._current_time", lambda _: local_now)
    settings = Settings(output_dir=tmp_path / "reports", timezone="America/Halifax")

    target = run_daily(settings, StaticProviders(_publication_report()), verifier=None)

    assert target == tmp_path / "reports" / "2026-07-17" / "report.html"
    html = target.read_text(encoding="utf-8")
    assert "neutral" in html
    assert "2026-07-17" in html
    validate_report_output(target)


def test_as_of_controls_output_folder_and_report_date(tmp_path: Path) -> None:
    target = run_daily(
        Settings(output_dir=tmp_path / "reports"),
        StaticProviders(_publication_report()),
        verifier=None,
        as_of=date(2026, 7, 17),
    )

    assert target.parent.name == "2026-07-17"
    assert "2026-07-17" in target.read_text(encoding="utf-8")


@pytest.mark.parametrize("failure_kind", ["provider", "verifier"])
def test_provider_or_verifier_failure_writes_nonblank_degraded_report(
    tmp_path: Path, failure_kind: str
) -> None:
    reason = f"{failure_kind} unavailable"
    providers = FailingProviders(reason) if failure_kind == "provider" else StaticProviders()

    def fail_verification(_: DailyReport) -> None:
        if failure_kind == "verifier":
            raise RuntimeError(reason)

    target = run_daily(
        Settings(output_dir=tmp_path / "reports"), providers, verifier=fail_verification
    )
    html = target.read_text(encoding="utf-8")

    assert target.stat().st_size > 100
    assert reason in html
    assert "timestamp" in html.lower()
    assert 'class="disclaimer"' in html


def test_degraded_reason_redacts_secrets(tmp_path: Path) -> None:
    secret = "do-not-leak-this-value"

    target = run_daily(
        Settings(output_dir=tmp_path / "reports"),
        FailingProviders(f"Authorization: Bearer {secret}"),
        verifier=None,
    )
    html = target.read_text(encoding="utf-8")

    assert secret not in html
    assert "Authorization=[" in html


def test_invalid_provider_payload_does_not_leak_pydantic_input(tmp_path: Path) -> None:
    secret = "do-not-leak-this-value"

    class InvalidProviders:
        def build_report_data(self) -> dict[str, str]:
            return {"generated_at": "invalid", "api_key": secret}

    with pytest.raises(ValueError) as raised:
        run_daily(Settings(output_dir=tmp_path / "reports"), InvalidProviders(), verifier=None)

    assert secret not in str(raised.value)
    assert not list((tmp_path / "reports").rglob("report.html"))


def test_failed_or_blank_render_does_not_replace_existing_good_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "reports" / "2026-07-17" / "report.html"
    output.parent.mkdir(parents=True)
    output.write_text("known-good-report", encoding="utf-8")

    def blank_render(_report: DailyReport, _template_dir: Path, candidate: Path) -> Path:
        candidate.write_text("", encoding="utf-8")
        return candidate

    monkeypatch.setattr("market_watch.pipeline._current_time", lambda _: PUBLICATION_NOW)
    monkeypatch.setattr("market_watch.pipeline.render_report", blank_render)

    with pytest.raises(ReportOutputError, match="blank"):
        run_daily(
            Settings(output_dir=tmp_path / "reports"),
            StaticProviders(_publication_report()),
            None,
        )

    assert output.read_text(encoding="utf-8") == "known-good-report"


@pytest.mark.parametrize(
    "invalid_case",
    [
        "stale_date",
        "stale_market_snapshot",
        "six_focus",
        "duplicate_focus",
        "case_duplicate_focus",
        "vetoed_focus",
        "score_symbol_mismatch",
        "incomplete_watchlist",
        "missing_provenance",
    ],
)
def test_invalid_prepared_report_never_replaces_existing_valid_report(
    tmp_path: Path,
    invalid_case: str,
) -> None:
    report = _publication_report()
    if invalid_case == "stale_date":
        stale_time = PUBLICATION_NOW - timedelta(days=1)
        report = report.model_copy(
            update={
                "generated_at": stale_time,
                "report_date": stale_time.date(),
                "market": report.market.model_copy(update={"generated_at": stale_time}),
            }
        )
    elif invalid_case == "stale_market_snapshot":
        report = report.model_copy(
            update={
                "market": report.market.model_copy(
                    update={"generated_at": PUBLICATION_NOW - timedelta(hours=5)}
                )
            }
        )
    elif invalid_case == "six_focus":
        report = report.model_copy(
            update={"focus": [_publication_stock(symbol) for symbol in "ABCDEF"]}
        )
    elif invalid_case == "duplicate_focus":
        report = report.model_copy(update={"focus": [_publication_stock("A")] * 2})
    elif invalid_case == "case_duplicate_focus":
        report = report.model_copy(
            update={"focus": [_publication_stock("AAPL"), _publication_stock("aapl")]}
        )
    elif invalid_case == "vetoed_focus":
        report = report.model_copy(update={"focus": [_publication_stock("A", vetoed=True)]})
    elif invalid_case == "score_symbol_mismatch":
        report = report.model_copy(
            update={"focus": [_publication_stock("A", score_symbol="OTHER")]}
        )
    elif invalid_case == "incomplete_watchlist":
        report = report.model_copy(update={"watchlist": report.watchlist[:-1]})
    elif invalid_case == "missing_provenance":
        incomplete = report.market.evidence[0].model_copy(update={"retrieved_at": None})
        report = report.model_copy(
            update={"market": report.market.model_copy(update={"evidence": [incomplete]})}
        )

    output = tmp_path / "reports" / "2026-07-17" / "report.html"
    output.parent.mkdir(parents=True)
    output.write_text("known-good-report", encoding="utf-8")

    with pytest.raises(ValueError):
        run_daily(
            Settings(output_dir=tmp_path / "reports"),
            StaticProviders(report),
            verifier=None,
            as_of=date(2026, 7, 17),
        )

    assert output.read_text(encoding="utf-8") == "known-good-report"


@pytest.mark.parametrize(
    "invalid_case",
    [
        "normal_with_degradation",
        "degraded_without_reason",
        "closed_without_closure_flag",
        "closed_with_session_focus",
    ],
)
def test_publication_status_semantics_are_explicit_and_non_overwriting(
    tmp_path: Path,
    invalid_case: str,
) -> None:
    report = _publication_report()
    if invalid_case == "normal_with_degradation":
        report = report.model_copy(
            update={"report_status": "normal", "degraded_sources": ["provider unavailable"]}
        )
    elif invalid_case == "degraded_without_reason":
        report = report.model_copy(update={"report_status": "degraded"})
    elif invalid_case == "closed_without_closure_flag":
        report = report.model_copy(
            update={"report_status": "closed", "closure_reason": "XNYS closed"}
        )
    elif invalid_case == "closed_with_session_focus":
        report = report.model_copy(
            update={
                "report_status": "closed",
                "market_closed": True,
                "closure_reason": "XNYS closed",
            }
        )

    output = tmp_path / "reports" / "2026-07-17" / "report.html"
    output.parent.mkdir(parents=True)
    output.write_text("known-good-report", encoding="utf-8")

    with pytest.raises(ValueError):
        run_daily(
            Settings(output_dir=tmp_path / "reports"),
            StaticProviders(report),
            verifier=None,
            as_of=date(2026, 7, 17),
        )

    assert output.read_text(encoding="utf-8") == "known-good-report"


def test_manual_closed_report_can_be_published_explicitly(tmp_path: Path) -> None:
    report = _publication_report().model_copy(
        update={
            "report_status": "closed",
            "market_closed": True,
            "closure_reason": "XNYS closed",
            "top_candidates": [],
            "focus": [],
        }
    )

    target = run_daily(
        Settings(output_dir=tmp_path / "reports"),
        StaticProviders(report),
        verifier=None,
        as_of=date(2026, 7, 17),
    )

    html = target.read_text(encoding="utf-8")
    assert "XNYS closed" in html
    assert "休市提示" in html


def test_cli_prints_only_absolute_validated_report_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "cache" / "daily_report.json"
    source.parent.mkdir(parents=True)
    source.write_text(_publication_report().model_dump_json(), encoding="utf-8")
    monkeypatch.setenv("MARKET_WATCH_OUTPUT_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("MARKET_WATCH_CACHE_DIR", str(tmp_path / "cache"))

    result = RUNNER.invoke(app, ["run", "--as-of", "2026-07-17"])

    assert result.exit_code == 0
    lines = [line for line in result.stdout.splitlines() if line]
    assert len(lines) == 1
    target = Path(lines[0])
    assert target.is_absolute() and target.exists()
    validate_report_output(target)


def test_cli_invalid_prepared_json_fails_without_replacing_existing_report(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "daily_report.json").write_text("{not-json", encoding="utf-8")
    output = tmp_path / "reports" / "2026-07-17" / "report.html"
    output.parent.mkdir(parents=True)
    output.write_text("known-good-report", encoding="utf-8")
    monkeypatch.setenv("MARKET_WATCH_OUTPUT_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("MARKET_WATCH_CACHE_DIR", str(cache))
    monkeypatch.setattr("market_watch.pipeline._current_time", lambda _: PUBLICATION_NOW)

    result = RUNNER.invoke(app, ["run", "--as-of", "2026-07-17"])

    assert result.exit_code != 0
    assert output.read_text(encoding="utf-8") == "known-good-report"
    assert "malformed JSON" in result.stderr


@pytest.mark.parametrize("directive", ["Buy the shares now", "Buy NVDA now"])
def test_cli_rejects_trading_directive_in_prepared_report_without_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    directive: str,
) -> None:
    report = _publication_report()
    horizon = report.focus[0].horizons[0].model_copy(
        update={"positives": [directive]}
    )
    focus = report.focus[0].model_copy(
        update={"horizons": [horizon, *report.focus[0].horizons[1:]]}
    )
    source = tmp_path / "cache" / "daily_report.json"
    source.parent.mkdir(parents=True)
    source.write_text(
        report.model_copy(update={"focus": [focus]}).model_dump_json(),
        encoding="utf-8",
    )
    output = tmp_path / "reports" / "2026-07-17" / "report.html"
    output.parent.mkdir(parents=True)
    output.write_text("known-good-report", encoding="utf-8")
    monkeypatch.setenv("MARKET_WATCH_OUTPUT_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("MARKET_WATCH_CACHE_DIR", str(tmp_path / "cache"))

    result = RUNNER.invoke(app, ["run", "--as-of", "2026-07-17"])

    assert result.exit_code != 0
    assert "trading directive" in result.stderr
    assert output.read_text(encoding="utf-8") == "known-good-report"


@pytest.mark.parametrize(
    "invalid_conflict",
    [
        {"score_impact": 0},
        {"left": {"url": None}},
        {"right": {"url": None}},
        {"right": {"url": "javascript:alert(1)"}},
        {"likely_cause": "   "},
        {"adopted_value": "   "},
        {"confidence_impact": 0},
        {"confidence_impact": 0.1},
    ],
)
def test_cli_rejects_incomplete_unresolved_conflict_without_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    invalid_conflict: dict[str, object],
) -> None:
    report = _publication_report()
    payload = report.model_dump(mode="json")
    conflict = _publication_conflict().model_dump(mode="json")
    for key, value in invalid_conflict.items():
        if key in {"left", "right"}:
            conflict[key].update(value)
        else:
            conflict[key] = value
    payload["focus"][0]["conflicts"] = [conflict]
    source = tmp_path / "cache" / "daily_report.json"
    source.parent.mkdir(parents=True)
    source.write_text(json.dumps(payload), encoding="utf-8")
    output = tmp_path / "reports" / "2026-07-17" / "report.html"
    output.parent.mkdir(parents=True)
    output.write_text("known-good-report", encoding="utf-8")
    monkeypatch.setenv("MARKET_WATCH_OUTPUT_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("MARKET_WATCH_CACHE_DIR", str(tmp_path / "cache"))

    result = RUNNER.invoke(app, ["run", "--as-of", "2026-07-17"])

    assert result.exit_code != 0
    assert output.read_text(encoding="utf-8") == "known-good-report"


@pytest.mark.parametrize(
    "neutral_text",
    [
        "The competitive position improved",
        "Capital allocation remains disciplined",
        "产品配置覆盖企业客户与边缘场景",
    ],
)
def test_publication_accepts_neutral_research_language(
    tmp_path: Path,
    neutral_text: str,
) -> None:
    report = _publication_report()
    horizon = report.focus[0].horizons[0].model_copy(update={"positives": [neutral_text]})
    focus = report.focus[0].model_copy(
        update={"horizons": [horizon, *report.focus[0].horizons[1:]]}
    )

    target = run_daily(
        Settings(output_dir=tmp_path / "reports"),
        StaticProviders(report.model_copy(update={"focus": [focus]})),
        verifier=None,
        as_of=date(2026, 7, 17),
    )

    assert neutral_text in target.read_text(encoding="utf-8")


def test_cli_exits_nonzero_and_prints_no_path_when_output_is_unrecoverable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MARKET_WATCH_OUTPUT_DIR", str(tmp_path / "reports"))
    monkeypatch.setenv("MARKET_WATCH_CACHE_DIR", str(tmp_path / "cache"))

    def fail_run(*_args: object, **_kwargs: object) -> Path:
        raise OSError("disk unavailable")

    monkeypatch.setattr("market_watch.cli.run_daily", fail_run)

    result = RUNNER.invoke(app, ["run"])

    assert result.exit_code != 0
    assert ".html" not in result.stdout
    assert "daily run failed" in result.stderr.lower()


def test_output_validator_rejects_missing_or_incomplete_files(tmp_path: Path) -> None:
    with pytest.raises(ReportOutputError, match="does not exist"):
        validate_report_output(tmp_path / "missing.html")
    incomplete = tmp_path / "incomplete.html"
    incomplete.write_text("<!doctype html><html></html>", encoding="utf-8")
    with pytest.raises(ReportOutputError, match="required content"):
        validate_report_output(incomplete)


def test_run_script_has_safe_runtime_selection_and_argument_forwarding() -> None:
    script = Path(__file__).parents[1] / "scripts" / "run_daily.ps1"
    content = script.read_text(encoding="utf-8")

    required = (
        "$PSScriptRoot",
        ".venv\\Scripts\\python.exe",
        "MARKET_WATCH_WORKSPACE_PYTHON",
        "Test-Path -LiteralPath",
        "-m market_watch.cli run",
        "$LASTEXITCODE",
        "@CliArguments",
        "Push-Location",
        "Pop-Location",
        "catch { return $false }",
        "sys.version_info >= (3, 11)",
    )
    for text in required:
        assert text in content
    assert "Invoke-Expression" not in content
    assert "api_key" not in content.lower()
    assert "token=" not in content.lower()
    assert os.linesep or content


def test_run_script_works_from_arbitrary_cwd_and_propagates_child_exit_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    powershell = shutil.which("powershell.exe")
    if powershell is None:
        pytest.skip("Windows PowerShell is unavailable")

    source_script = Path(__file__).parents[1] / "scripts" / "run_daily.ps1"
    project_root = tmp_path / "project"
    copied_script = project_root / "scripts" / "run_daily.ps1"
    copied_script.parent.mkdir(parents=True)
    copied_script.write_text(source_script.read_text(encoding="utf-8"), encoding="utf-8")

    capture = tmp_path / "child-invocation.txt"
    fake_python = tmp_path / "fake-python.cmd"
    fake_python.write_text(
        "@echo off\n"
        'if "%~1"=="-c" exit /b 0\n'
        '> "%MARKET_WATCH_TEST_CAPTURE%" echo %CD%^|%~1^|%~2^|%~3^|%~4^|%~5\n'
        "exit /b 23\n",
        encoding="utf-8",
    )
    outside_cwd = tmp_path / "outside"
    outside_cwd.mkdir()
    monkeypatch.setenv("MARKET_WATCH_WORKSPACE_PYTHON", str(fake_python))
    monkeypatch.setenv("MARKET_WATCH_TEST_CAPTURE", str(capture))

    result = subprocess.run(
        [powershell, "-NoProfile", "-File", str(copied_script), "--as-of", "2026-07-18"],
        cwd=outside_cwd,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 23
    invoked_cwd, *arguments = capture.read_text(encoding="utf-8").strip().split("|")
    assert Path(invoked_cwd).resolve() == project_root.resolve()
    assert arguments == ["-m", "market_watch.cli", "run", "--as-of", "2026-07-18"]
