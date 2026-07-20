from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from market_watch.config import Settings
from market_watch.models import (
    CandidateScore,
    DailyReport,
    Evidence,
    HorizonView,
    MarketSnapshot,
    StockResearch,
    UpcomingEvent,
)


def test_default_weights_and_watchlist() -> None:
    settings = Settings()

    assert settings.weights.quant == 60
    assert settings.weights.research == 40
    assert settings.watchlist == (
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
    assert settings.alpha_daily_budget == 25


def test_candidate_total_is_derived_and_bounded() -> None:
    score = CandidateScore(symbol="IBM", quant=51.0, research=31.0, confidence=0.8)

    assert score.total == 82.0


def _horizon(name: str) -> HorizonView:
    return HorizonView(
        horizon=name,
        positives=[],
        counterevidence=[],
        risks=[],
        invalidation=[],
        key_observations=[],
        confidence=0.5,
    )


@pytest.mark.parametrize(
    "horizons",
    [
        [_horizon("short"), _horizon("medium")],
        [_horizon("short"), _horizon("short"), _horizon("long")],
        [_horizon("short"), _horizon("medium"), _horizon("long"), _horizon("long")],
    ],
)
def test_stock_research_requires_exactly_one_of_each_horizon(
    horizons: list[HorizonView],
) -> None:
    with pytest.raises(ValidationError, match="exactly one short, medium, and long"):
        StockResearch(
            symbol="IBM",
            score=CandidateScore(symbol="IBM", quant=30, research=20, confidence=0.5),
            horizons=horizons,
            evidence=[],
        )


def test_new_research_fields_have_backward_compatible_defaults() -> None:
    stock = StockResearch(
        symbol="IBM",
        score=CandidateScore(symbol="IBM", quant=30, research=20, confidence=0.5),
        horizons=[_horizon("short"), _horizon("medium"), _horizon("long")],
        evidence=[],
    )

    assert stock.core_drivers == []
    assert stock.deduction_reasons == []
    assert stock.score_change is None
    assert all(item.score is None for item in stock.horizons)


def test_new_daily_report_fields_have_backward_compatible_defaults() -> None:
    now = datetime(2026, 7, 18, tzinfo=timezone.utc)
    report = DailyReport(
        generated_at=now,
        market=MarketSnapshot(
            generated_at=now,
            regime="中性",
            risk_score=50,
            metrics={},
            evidence=[],
        ),
        top_candidates=[],
        focus=[],
        watchlist=[],
    )

    assert report.report_date is None
    assert report.market_thesis == ""
    assert report.macro_impact_chain == []
    assert report.scan_stats == {}
    assert report.economic_events == []
    assert report.earnings_events == []
    assert report.company_events == []
    assert report.methodology == []
    assert report.market_closed is False
    assert report.closure_reason is None
    assert report.major_risks == []


def test_daily_report_infers_explicit_publication_status_for_legacy_payloads() -> None:
    now = datetime(2026, 7, 18, tzinfo=timezone.utc)
    base = {
        "generated_at": now,
        "market": MarketSnapshot(
            generated_at=now,
            regime="中性",
            risk_score=50,
            metrics={},
            evidence=[],
        ),
        "top_candidates": [],
        "focus": [],
        "watchlist": [],
    }

    assert DailyReport(**base).report_status == "normal"
    assert DailyReport(**base, degraded_sources=["provider unavailable"]).report_status == "degraded"
    assert DailyReport(**base, market_closed=True).report_status == "closed"


def test_provenance_timestamps_and_event_sources_have_safe_defaults() -> None:
    now = datetime(2026, 7, 18, tzinfo=timezone.utc)
    evidence = Evidence(
        claim="价格",
        value="100",
        source="交易所",
        observed_at=now,
        backend="test",
    )
    event = UpcomingEvent(scheduled_at=now, title="事件", impact="待观察")

    assert evidence.retrieved_at is None
    assert event.source == ""
    assert event.url is None
    assert event.observed_at is None
    assert event.retrieved_at is None
    assert event.backend == ""
