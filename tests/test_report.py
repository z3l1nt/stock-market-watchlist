from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from market_watch.models import (
    CandidateScore,
    Conflict,
    DailyReport,
    Evidence,
    HorizonView,
    MarketSnapshot,
    StockResearch,
)
from market_watch.report import render_report


NOW = datetime(2026, 7, 18, 12, 0, tzinfo=timezone.utc)
OBSERVED = datetime(2026, 7, 18, 11, 45, tzinfo=timezone.utc)
TEMPLATE_DIR = Path(__file__).parents[1] / "templates"


def _evidence(source: str, value: str, *, observed_at: datetime = OBSERVED) -> Evidence:
    return Evidence(
        claim="盘前价格",
        value=value,
        source=source,
        url="https://example.test/quote",
        observed_at=observed_at,
        backend="test-backend",
    )


def _horizon(name: str, confidence: float) -> HorizonView:
    return HorizonView(
        horizon=name,
        positives=[f"{name}有利证据"],
        counterevidence=[f"{name}反方证据"],
        risks=[f"{name}风险"],
        invalidation=[f"{name}失效条件"],
        key_observations=[f"{name}关键观察"],
        confidence=confidence,
    )


def _stock(symbol: str = "NVDA") -> StockResearch:
    left = _evidence("纳斯达克", "172.40")
    right = _evidence(
        "备用行情源",
        "171.95",
        observed_at=datetime(2026, 7, 18, 11, 40, tzinfo=timezone.utc),
    )
    score = CandidateScore(symbol=symbol, quant=51, research=31, confidence=0.82)
    return StockResearch(
        symbol=symbol,
        score=score,
        horizons=[
            _horizon("short", 0.84),
            _horizon("medium", 0.80),
            _horizon("long", 0.81),
        ],
        evidence=[left],
        conflicts=[
            Conflict(
                field="盘前价格",
                left=left,
                right=right,
                adopted_value="采用纳斯达克同一盘前时点口径：172.40",
                likely_cause="刷新延迟",
                score_impact=-2,
            )
        ],
    )


def _report(*, symbol: str = "NVDA", degraded: bool = True) -> DailyReport:
    stock = _stock(symbol)
    market_evidence = _evidence("CBOE", "17.4")
    return DailyReport(
        generated_at=NOW,
        market=MarketSnapshot(
            generated_at=OBSERVED,
            regime="谨慎偏多",
            risk_score=68,
            metrics={"VIX": 17.4, "US 10Y": "4.18%", "市场宽度": "62%"},
            evidence=[market_evidence],
        ),
        top_candidates=[stock.score],
        focus=[stock],
        watchlist=[stock],
        degraded_sources=["Alpha Vantage rate limited"] if degraded else [],
    )


def test_html_contains_complete_dashboard_research_and_disclosures(tmp_path: Path) -> None:
    target = render_report(_report(), TEMPLATE_DIR, tmp_path / "daily.html")

    html = target.read_text(encoding="utf-8")
    required_text = (
        "美股晨报",
        "生成时间",
        "数据新鲜度",
        "谨慎偏多",
        "风险分",
        "关键指标",
        "今日重点",
        "NVDA",
        "82",
        "量化 51/60",
        "基本面与事件 31/40",
        "短线",
        "中期",
        "长期",
        "自选股监控",
        "数据源降级",
        "Alpha Vantage rate limited",
        "数据矛盾",
        "纳斯达克",
        "备用行情源",
        "172.40",
        "171.95",
        "2026-07-18 11:45 UTC",
        "2026-07-18 11:40 UTC",
        "刷新延迟",
        "采用纳斯达克同一盘前时点口径：172.40",
        "评分影响 -2",
        "不构成投资、交易、税务或法律建议",
    )
    for text in required_text:
        assert text in html

    assert '<div class="horizon short">' in html
    assert '<div class="conflict" aria-label="数据矛盾：盘前价格">' in html
    assert "&lt;div class=&#34;horizon" not in html
    assert target == tmp_path / "daily.html"
    assert target.read_bytes().startswith(b"<!doctype html>")


def test_untrusted_content_is_escaped_and_sensitive_assignments_are_redacted(
    tmp_path: Path,
) -> None:
    report = _report(symbol='<script>alert("x")</script>')
    report.degraded_sources = [
        '<img src=x onerror=alert(1)> api_key="super-secret"; Cookie: session=raw-cookie; '
        "Authorization: Bearer bearer-secret"
    ]

    html = render_report(report, TEMPLATE_DIR, tmp_path / "safe.html").read_text(encoding="utf-8")

    assert '<script>alert("x")</script>' not in html
    assert "&lt;script&gt;alert" in html
    assert "<img src=x" not in html
    assert "super-secret" not in html
    assert "raw-cookie" not in html
    assert "bearer-secret" not in html
    assert "[已隐藏]" in html


def test_render_is_atomic_when_replacement_fails(tmp_path: Path) -> None:
    target = tmp_path / "daily.html"
    target.write_text("previous complete report", encoding="utf-8")

    with patch("market_watch.report.os.replace", side_effect=OSError("disk unavailable")):
        with pytest.raises(OSError, match="disk unavailable"):
            render_report(_report(), TEMPLATE_DIR, target)

    assert target.read_text(encoding="utf-8") == "previous complete report"
    assert list(tmp_path.glob(f".{target.name}.*.tmp")) == []


def test_mobile_single_file_style_contract(tmp_path: Path) -> None:
    html = render_report(_report(), TEMPLATE_DIR, tmp_path / "mobile.html").read_text(
        encoding="utf-8"
    )
    compact = "".join(html.lower().split())

    assert '<metaname="viewport"content="width=device-width,initial-scale=1">' in compact
    assert "box-sizing:border-box" in compact
    assert "overflow-x:hidden" in compact
    assert ".table-scroll" in html
    assert "overflow-x: auto" in html
    assert "@media (max-width: 520px)" in html
    assert "min-width: 0" in html
    assert "https://cdn" not in html
    assert "<script" not in html.lower()
    assert "<link" not in html.lower()
    assert "aria-label=\"风险分 68/100\"" in html
    assert "风险分越高表示当前市场不确定性越高" in html
