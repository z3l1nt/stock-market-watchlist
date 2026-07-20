from datetime import date, datetime, timezone
from pathlib import Path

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


class StaticProviders:
    def __init__(self, report: DailyReport) -> None:
        self.report = report

    def build_report_data(self) -> DailyReport:
        return self.report


class DisabledAlphaVantageProviders:
    def build_report_data(self) -> DailyReport:
        raise RuntimeError("Alpha Vantage disabled; using fallback sources")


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
        top_candidates=candidates or [],
        focus=focus or [],
        watchlist=[],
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
    forbidden = ["apikey=", "YOUR_API_KEY"]
    for path in Path("src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert all(item not in text for item in forbidden)


def test_acceptance_normal_report_has_a_nonblank_published_html_path(tmp_path: Path) -> None:
    target, html = _run(tmp_path, _report(), as_of=date(2026, 7, 17))

    assert target == tmp_path / "reports" / "2026-07-17" / "report.html"
    assert "neutral fixture" in html
    assert 'class="disclaimer"' in html


def test_acceptance_disabled_alpha_vantage_publishes_degraded_html(tmp_path: Path) -> None:
    target = run_daily(
        Settings(output_dir=tmp_path / "reports"),
        DisabledAlphaVantageProviders(),
        verifier=None,
        as_of=date(2026, 7, 17),
    )
    html = target.read_text(encoding="utf-8")

    assert target.stat().st_size > 100
    assert "Alpha Vantage disabled; using fallback sources" in html
    assert "数据源降级" in html


def test_acceptance_conflicting_closes_show_conflict_and_negative_score_impact(tmp_path: Path) -> None:
    left = _evidence("source one", "100.00")
    right = _evidence("source two", "101.00")
    conflict = Conflict(
        field="close",
        left=left,
        right=right,
        adopted_value=None,
        likely_cause="fixture timestamp mismatch",
        score_impact=-2,
    )
    _, html = _run(
        tmp_path,
        _report(focus=[_stock("CONFLICT", conflict=conflict)]),
        as_of=date(2026, 7, 17),
    )

    assert "数据矛盾" in html
    assert "source one" in html and "source two" in html
    assert "评分影响 -2" in html


def test_acceptance_three_eligible_candidates_are_not_padded_to_five(tmp_path: Path) -> None:
    candidates = [
        CandidateScore(symbol=symbol, quant=40, research=20, confidence=0.7)
        for symbol in ("AAA", "BBB", "CCC")
    ]
    _, html = _run(tmp_path, _report(candidates=candidates), as_of=date(2026, 7, 17))

    for symbol in ("AAA", "BBB", "CCC"):
        assert html.count(f">{symbol}<") == 1
    assert ">DDD<" not in html and ">EEE<" not in html


def test_acceptance_weekend_publishes_simplified_macro_event_report(tmp_path: Path) -> None:
    target, html = _run(
        tmp_path,
        _report(market_closed=True),
        as_of=date(2026, 7, 18),
    )

    assert target == tmp_path / "reports" / "2026-07-18" / "report.html"
    assert "Weekend: macro and events only" in html
    assert "Fixture macro event" in html
    assert "不构成投资" in html
