import re
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from market_watch.calendar import is_scheduled_run
from market_watch.config import Settings
from market_watch.models import (
    CandidateScore,
    Conflict,
    DailyReport,
    Evidence,
    HorizonView,
    MarketSnapshot,
    StockResearch,
    UpcomingEvent,
)
from market_watch.pipeline import run_daily


NOW = datetime(2026, 7, 18, 12, 0, tzinfo=timezone.utc)
FULL_DISCLAIMER = "不构成投资、交易、税务或法律建议"
WATCHLIST = (
    "INTC",
    "OUST",
    "MRVL",
    "SYM",
    "GLW",
    "VRT",
    "NVDA",
    "TSM",
    "SPCX",
    "CGNX",
    "IBM",
    "CBRS",
)


class StaticProviders:
    def __init__(self, report: DailyReport) -> None:
        self.report = report

    def build_report_data(self) -> DailyReport:
        return self.report


class DisabledAlphaVantageProviders:
    def build_report_data(self) -> DailyReport:
        report = _report(
            candidates=[CandidateScore(symbol="FALLBACK", quant=42, research=28, confidence=0.7)],
            focus=[_stock("FALLBACK")],
            watchlist=[_stock("INTC")],
            degraded_sources=["Alpha Vantage disabled; fallback sources used"],
        )
        market = report.market.model_copy(
            update={"evidence": [_evidence("fallback fixture source", "18.0")]}
        )
        return report.model_copy(update={"market": market})


def _evidence(source: str, value: str) -> Evidence:
    return Evidence(
        claim="close",
        value=value,
        source=source,
        observed_at=NOW,
        retrieved_at=NOW,
        backend="acceptance-fixture",
    )


def _stock(symbol: str, *, conflict: Conflict | None = None) -> StockResearch:
    score = CandidateScore(symbol=symbol, quant=45, research=30, confidence=0.8)
    horizons = [
        HorizonView(
            horizon=horizon,
            score=75,
            positives=["fixture positive"],
            counterevidence=["fixture counterevidence"],
            risks=["fixture risk"],
            invalidation=["fixture invalidation"],
            key_observations=["fixture observation"],
            confidence=0.8,
        )
        for horizon in ("short", "medium", "long")
    ]
    return StockResearch(
        symbol=symbol,
        score=score,
        horizons=horizons,
        evidence=[_evidence("primary fixture", "100.00")],
        conflicts=[] if conflict is None else [conflict],
    )


def _report(
    *,
    candidates: list[CandidateScore] | None = None,
    focus: list[StockResearch] | None = None,
    watchlist: list[StockResearch] | None = None,
    degraded_sources: list[str] | None = None,
    market_closed: bool = False,
) -> DailyReport:
    return DailyReport(
        generated_at=NOW,
        market=MarketSnapshot(
            generated_at=NOW,
            regime="neutral fixture",
            risk_score=50,
            metrics={"VIX": 18.0},
            evidence=[_evidence("primary fixture", "18.0")],
        ),
        top_candidates=candidates if candidates is not None else [
            CandidateScore(symbol="FOCUS", quant=45, research=30, confidence=0.8)
        ],
        focus=focus if focus is not None else [_stock("FOCUS")],
        watchlist=watchlist if watchlist is not None else [_stock("INTC")],
        degraded_sources=degraded_sources or [],
        market_closed=market_closed,
        closure_reason="Weekend: macro and events only" if market_closed else None,
        economic_events=(
            [
                UpcomingEvent(
                    scheduled_at=NOW,
                    title="Fixture macro event",
                    impact="Informational only",
                    source="fixture calendar",
                )
            ]
            if market_closed
            else []
        ),
        methodology=["Quantitative scoring: 60/60", "Fundamentals and events: 40/40"],
    )


def _run(tmp_path: Path, report: DailyReport, *, as_of: date) -> tuple[Path, str]:
    target = run_daily(
        Settings(output_dir=tmp_path / "reports"), StaticProviders(report), verifier=None, as_of=as_of
    )
    html = target.read_text(encoding="utf-8")
    assert html.strip()
    return target, html


def test_operations_covers_required_runbook() -> None:
    text = Path("docs/operations.md").read_text(encoding="utf-8")
    for phrase in [
        "America/Halifax",
        "Agent Reach",
        "OpenCLI",
        "Alpha Vantage",
        "数据矛盾",
        "不构成投资建议",
    ]:
        assert phrase in text


def test_tracked_files_do_not_contain_api_key_marker() -> None:
    api, key, your = "api", "key", "YOUR"
    forbidden = (f"{api}{key}=", f"{your}_API_{key.upper()}")
    text_extensions = {
        ".cfg",
        ".html",
        ".ini",
        ".j2",
        ".json",
        ".md",
        ".ps1",
        ".py",
        ".toml",
        ".txt",
        ".yaml",
        ".yml",
    }
    tracked = subprocess.run(
        ["git", "ls-files"], check=True, capture_output=True, text=True
    ).stdout.splitlines()
    paths = [
        Path(item)
        for item in tracked
        if Path(item).suffix.lower() in text_extensions and not item.startswith("docs/superpowers/")
    ]

    assert Path("README.md") in paths
    assert Path("docs/operations.md") in paths
    assert Path("tests/test_acceptance.py") in paths
    assert Path("scripts/run_daily.ps1") in paths
    assert Path("templates/daily_report.html.j2") in paths
    assert Path("pyproject.toml") in paths
    for path in paths:
        text = path.read_text(encoding="utf-8")
        assert all(marker.casefold() not in text.casefold() for marker in forbidden), path


def test_configuration_and_runbook_lock_the_approved_universe() -> None:
    settings = Settings()
    runbook = Path("docs/operations.md").read_text(encoding="utf-8")

    assert settings.watchlist == WATCHLIST
    assert (settings.weights.quant, settings.weights.research) == (60, 40)
    assert settings.min_price == 5.0
    assert settings.min_avg_dollar_volume_20d == 20_000_000.0
    for phrase in (
        "NYSE",
        "Nasdaq",
        "NYSE American",
        "common stock",
        "ADR",
        "ETF",
        "preferred shares",
        "warrants",
        "rights",
        "units",
        "OTC",
        "USD 5.00",
        "USD 20,000,000",
    ):
        assert phrase in runbook


def test_acceptance_normal_report_has_a_nonblank_published_html_path(tmp_path: Path) -> None:
    target, html = _run(
        tmp_path,
        _report(
            candidates=[CandidateScore(symbol="FOCUS", quant=45, research=30, confidence=0.8)],
            focus=[_stock("FOCUS")],
            watchlist=[_stock("INTC")],
        ),
        as_of=date(2026, 7, 17),
    )

    assert target == tmp_path / "reports" / "2026-07-17" / "report.html"
    assert "neutral fixture" in html
    assert ">FOCUS<" in html
    assert ">INTC<" in html
    assert FULL_DISCLAIMER in html


def test_acceptance_disabled_alpha_vantage_publishes_degraded_html(tmp_path: Path) -> None:
    target = run_daily(
        Settings(output_dir=tmp_path / "reports"),
        DisabledAlphaVantageProviders(),
        verifier=None,
        as_of=date(2026, 7, 17),
    )
    html = target.read_text(encoding="utf-8")

    assert target.stat().st_size > 100
    assert "Alpha Vantage disabled; fallback sources used" in html
    assert "数据源降级" in html
    assert "fallback fixture source" in html
    assert ">FALLBACK<" in html
    assert ">INTC<" in html


def test_acceptance_conflicting_closes_show_conflict_and_negative_score_impact(tmp_path: Path) -> None:
    left = _evidence("source one", "100.00")
    right = _evidence("source two", "101.00").model_copy(
        update={"observed_at": datetime(2026, 7, 18, 11, 58, tzinfo=timezone.utc)}
    )
    conflict = Conflict(
        field="close",
        left=left,
        right=right,
        adopted_value="Use source one session-close convention",
        likely_cause="fixture timestamp mismatch",
        score_impact=-2,
    )
    _, html = _run(
        tmp_path,
        _report(focus=[_stock("CONFLICT", conflict=conflict)]),
        as_of=date(2026, 7, 17),
    )

    assert "数据矛盾" in html
    for phrase in (
        "source one",
        "source two",
        "100.00",
        "101.00",
        "2026-07-18 12:00 UTC",
        "2026-07-18 11:58 UTC",
        "fixture timestamp mismatch",
        "Use source one session-close convention",
    ):
        assert phrase in html
    assert "评分影响 -2" in html


def test_acceptance_three_eligible_candidates_are_not_padded_to_five(tmp_path: Path) -> None:
    candidates = [
        CandidateScore(symbol=symbol, quant=40, research=20, confidence=0.7)
        for symbol in ("AAA", "BBB", "CCC")
    ]
    focus = [_stock(symbol) for symbol in ("AAA", "BBB", "CCC")]
    _, html = _run(
        tmp_path,
        _report(candidates=candidates, focus=focus, watchlist=[]),
        as_of=date(2026, 7, 17),
    )

    focus_html = html.split('id="focus-title"', 1)[1].split('id="ranking-title"', 1)[0]
    focus_symbols = re.findall(r'<div class="stock-symbol">([^<]+)</div>', focus_html)
    assert focus_symbols == ["AAA", "BBB", "CCC"]


def test_acceptance_weekend_publishes_simplified_macro_event_report(tmp_path: Path) -> None:
    weekend_at_run_time = datetime(2026, 7, 18, 9, 0, tzinfo=ZoneInfo("America/Halifax"))
    session_report = _report(
        candidates=[CandidateScore(symbol="SESSION", quant=45, research=30, confidence=0.8)],
        focus=[_stock("SESSION")],
        watchlist=[_stock("INTC")],
    )
    assert is_scheduled_run(weekend_at_run_time) is False
    assert session_report.top_candidates and session_report.focus and session_report.watchlist
    weekend_report = session_report.model_copy(
        update={
            "market_closed": True,
            "closure_reason": "Weekend: macro and events only",
            "top_candidates": [],
            "focus": [],
            "watchlist": [],
            "economic_events": [
                UpcomingEvent(
                    scheduled_at=NOW,
                    title="Fixture macro event",
                    impact="Informational only",
                    source="fixture calendar",
                )
            ],
        }
    )
    target, html = _run(
        tmp_path,
        weekend_report,
        as_of=date(2026, 7, 18),
    )

    assert target == tmp_path / "reports" / "2026-07-18" / "report.html"
    assert "Weekend: macro and events only" in html
    assert "Fixture macro event" in html
    assert ">SESSION<" not in html and ">INTC<" not in html
    assert FULL_DISCLAIMER in html
