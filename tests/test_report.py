from datetime import datetime, timezone
from pathlib import Path
import re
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
    UpcomingEvent,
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
        retrieved_at=NOW,
        backend="test-backend",
    )


def _horizon(name: str, confidence: float) -> HorizonView:
    scores = {"short": 84, "medium": 80, "long": 81}
    return HorizonView(
        horizon=name,
        score=scores[name],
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
        core_drivers=["AI 数据中心需求强"],
        deduction_reasons=["估值与交易拥挤度偏高"],
        score_change=2.5,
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
    watchlist_stock = _stock("IBM")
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
        report_date=NOW.date(),
        market_thesis="收益率回落支持成长股，但就业数据与半导体拥挤度构成主要风险。",
        macro_impact_chain=["美债收益率回落", "成长股估值压力缓和", "高久期板块相对受益"],
        scan_stats={"扫描证券": 6124, "通过流动性筛选": 842, "深度复核": 20},
        economic_events=[
            UpcomingEvent(
                scheduled_at=NOW,
                title="美国零售销售",
                impact="影响利率预期",
                source="美国人口普查局日历",
                url="https://example.test/economic-calendar",
                observed_at=OBSERVED,
                retrieved_at=NOW,
                backend="calendar-backend",
            )
        ],
        earnings_events=[
            UpcomingEvent(scheduled_at=NOW, title="TSM 财报", impact="检验 AI 需求强度")
        ],
        company_events=[
            UpcomingEvent(scheduled_at=NOW, title="NVDA 产品发布", impact="观察新品采用")
        ],
        market_closed=True,
        closure_reason="美国市场假日休市",
        major_risks=["就业数据意外上行", "半导体交易拥挤度偏高"],
        methodology=["量化评分占 60%", "基本面与事件校验占 40%", "冲突会降低置信度"],
        top_candidates=[
            stock.score,
            CandidateScore(
                symbol="RISK",
                quant=55,
                research=20,
                confidence=0.4,
                vetoed=True,
                veto_reason="关键财务数据无法交叉验证",
            ),
        ],
        focus=[stock],
        watchlist=[watchlist_stock],
        degraded_sources=["Alpha Vantage rate limited"] if degraded else [],
    )


def test_html_contains_complete_dashboard_research_and_disclosures(tmp_path: Path) -> None:
    target = render_report(_report(), TEMPLATE_DIR, tmp_path / "daily.html")

    html = target.read_text(encoding="utf-8")
    required_text = (
        "美股晨报",
        "生成时间",
        "报告日期 2026-07-18",
        "数据新鲜度",
        "谨慎偏多",
        "风险分",
        "休市提示",
        "美国市场假日休市",
        "重大风险",
        "就业数据意外上行",
        "半导体交易拥挤度偏高",
        "收益率回落支持成长股，但就业数据与半导体拥挤度构成主要风险。",
        "宏观影响链",
        "美债收益率回落",
        "成长股估值压力缓和",
        "全市场扫描",
        "扫描证券",
        "6124",
        "关键指标",
        "今日重点",
        "NVDA",
        "82",
        "量化 51/60",
        "基本面与事件 31/40",
        "核心驱动",
        "AI 数据中心需求强",
        "扣分原因",
        "估值与交易拥挤度偏高",
        "短线",
        "周期评分 84/100",
        "中期",
        "周期评分 80/100",
        "长期",
        "周期评分 81/100",
        "自选股监控",
        "较上期 +2.5",
        "关键财务数据无法交叉验证",
        "否决",
        "数据源降级",
        "Alpha Vantage rate limited",
        "数据矛盾",
        "纳斯达克",
        "备用行情源",
        "172.40",
        "171.95",
        "2026-07-18 11:45 UTC",
        "2026-07-18 11:40 UTC",
        "数据时间",
        "抓取时间 2026-07-18 12:00 UTC",
        "刷新延迟",
        "采用纳斯达克同一盘前时点口径：172.40",
        "评分影响 -2",
        "https://example.test/quote",
        "test-backend",
        "未来事件日历",
        "美国零售销售",
        "美国人口普查局日历",
        "https://example.test/economic-calendar",
        "calendar-backend",
        "TSM 财报",
        "NVDA 产品发布",
        "方法说明",
        "量化评分占 60%",
        "结论：",
        "阅读方式：",
        "局限：",
        "不构成投资、交易、税务或法律建议",
    )
    for text in required_text:
        assert text in html

    assert '<div class="horizon short">' in html
    assert '<div class="conflict" aria-label="数据矛盾：盘前价格">' in html
    assert "&lt;div class=&#34;horizon" not in html
    watchlist_html = html.split('id="watchlist-title"', 1)[1].split('id="events-title"', 1)[0]
    assert "IBM" in watchlist_html
    assert "NVDA" not in watchlist_html
    assert "短线" in watchlist_html and "周期评分 84/100" in watchlist_html
    assert "中期" in watchlist_html and "周期评分 80/100" in watchlist_html
    assert "长期" in watchlist_html and "周期评分 81/100" in watchlist_html
    assert "short有利证据" in watchlist_html
    assert "medium反方证据" in watchlist_html
    assert "long关键观察" in watchlist_html
    assert target == tmp_path / "daily.html"
    assert target.read_bytes().startswith(b"<!doctype html>")


def test_conflict_disclosure_preserves_both_provenance_records_and_is_precise(
    tmp_path: Path,
) -> None:
    report = _report()
    conflict = report.focus[0].conflicts[0]
    report.focus[0].conflicts[0] = conflict.model_copy(
        update={
            "left": conflict.left.model_copy(
                update={
                    "url": "https://primary.example.test/quote/NVDA",
                    "backend": "exchange-feed",
                }
            ),
            "right": conflict.right.model_copy(
                update={
                    "url": "https://secondary.example.test/quote/NVDA",
                    "backend": "opencli-yahoo",
                }
            ),
        }
    )

    html = render_report(report, TEMPLATE_DIR, tmp_path / "conflict.html").read_text(
        encoding="utf-8"
    )

    for phrase in (
        "https://primary.example.test/quote/NVDA",
        "https://secondary.example.test/quote/NVDA",
        "exchange-feed",
        "opencli-yahoo",
        "数据时间 2026-07-18 11:45 UTC",
        "数据时间 2026-07-18 11:40 UTC",
        "抓取时间 2026-07-18 12:00 UTC",
        "刷新延迟",
        "采用纳斯达克同一盘前时点口径：172.40",
        "评分影响 -2",
        "置信度影响：",
        "未自动调整",
    ):
        assert phrase in html
    assert "该差异已计入置信度" not in html


def test_conflict_disclosure_renders_explicit_negative_confidence_impact(
    tmp_path: Path,
) -> None:
    report = _report()
    report.focus[0].conflicts[0] = report.focus[0].conflicts[0].model_copy(
        update={"confidence_impact": -0.15}
    )

    html = render_report(report, TEMPLATE_DIR, tmp_path / "confidence-impact.html").read_text(
        encoding="utf-8"
    )

    assert "置信度影响 -0.15</b>，结论需保留该冲突限制" in html


def test_untrusted_content_is_escaped_and_sensitive_assignments_are_redacted(
    tmp_path: Path,
) -> None:
    report = _report(symbol='<script>alert("x")</script>')
    secrets = (
        "basic-secret",
        "bearer-secret",
        "cookie-secret",
        "csrf-secret",
        "set-cookie-secret",
        "api-secret",
        "api-header-secret",
        "access-secret",
        "refresh-secret",
        "oauth-secret",
        "client-secret",
        "stock-secret",
        "realm=private",
        "scope=all",
        "Path=/",
        "HttpOnly",
        "Secure",
        "alpha-secret",
        "openai-secret",
        "aws-secret",
        "oauth-access-secret",
        "prefixed-refresh-secret",
        "prefixed-client-secret",
        "powershell-secret",
        "powershell-tail",
        "aws-ps-secret",
        "aws-ps-tail",
        "json-secret",
        "json-tail",
        "refresh-json-secret",
        "refresh-json-tail",
    )
    report.degraded_sources = [
        '<img src=x onerror=alert(1)> api_key="api-secret"',
        "Authorization: Basic basic-secret; realm=private",
        "Authorization=Bearer bearer-secret; scope=all",
        "Cookie: session=cookie-secret; csrftoken=csrf-secret; Path=/",
        "Set-Cookie=session=set-cookie-secret; HttpOnly; Secure",
        "X-API-Key: api-header-secret",
        "access_token='access-secret' refresh-token=refresh-secret",
        "oauth_token: oauth-secret client_secret = client-secret",
        "ALPHA_VANTAGE_API_KEY=alpha-secret",
        "OPENAI_API_KEY='openai-secret'",
        "AWS_SECRET_ACCESS_KEY: aws-secret",
        "OAUTH_ACCESS_TOKEN=oauth-access-secret",
        "MY_APP_REFRESH_TOKEN=prefixed-refresh-secret",
        "SERVICE_CLIENT_SECRET=prefixed-client-secret",
        "$env:OPENAI_API_KEY='powershell-secret;powershell-tail'",
        '$env:AWS_SECRET_ACCESS_KEY = "aws-ps-secret;aws-ps-tail"',
        '"ALPHA_VANTAGE_API_KEY": "json-secret,json-tail"',
        '"SERVICE_REFRESH_TOKEN": "refresh-json-secret;refresh-json-tail"',
    ]
    unsafe_evidence = report.focus[0].evidence[0]
    report.focus[0].evidence = [
        unsafe_evidence.model_copy(
            update={
                "url": "https://user:url-password@example.test/private",
                "value": "client_secret=stock-secret",
            }
        ),
        unsafe_evidence.model_copy(
            update={"url": "https://example.test/?access_token=query-secret"}
        ),
        unsafe_evidence.model_copy(update={"url": "javascript:script-secret"}),
        unsafe_evidence.model_copy(
            update={"url": "https://example.test/#oauth_token=fragment-secret"}
        ),
        unsafe_evidence.model_copy(
            update={"url": "https://example.test/?OPENAI_API_KEY=namespaced-query-secret"}
        ),
    ]

    html = render_report(report, TEMPLATE_DIR, tmp_path / "safe.html").read_text(encoding="utf-8")

    assert '<script>alert("x")</script>' not in html
    assert "&lt;script&gt;alert" in html
    assert "<img src=x" not in html
    for secret in secrets:
        assert secret not in html
    assert "url-password" not in html
    assert "query-secret" not in html
    assert "script-secret" not in html
    assert "fragment-secret" not in html
    assert "namespaced-query-secret" not in html
    assert "来源 URL 因安全策略已隐藏" in html
    assert "[已隐藏]" in html
    for label in (
        "OPENAI_API_KEY",
        "AWS_SECRET_ACCESS_KEY",
        "ALPHA_VANTAGE_API_KEY",
        "SERVICE_REFRESH_TOKEN",
    ):
        assert label in html


def test_camel_case_secrets_in_allowed_fields_and_urls_are_redacted(tmp_path: Path) -> None:
    report = _report()
    field_sentinel = "synthetic-field-value"
    metric_sentinel = "synthetic-metric-value"
    query_sentinel = "synthetic-query-value"
    report.market_thesis = f'clientSecret="{field_sentinel}"'
    report.market.metrics["accessToken"] = metric_sentinel
    report.focus[0].evidence[0] = report.focus[0].evidence[0].model_copy(
        update={"url": f"https://example.test/quote?accessToken={query_sentinel}"}
    )

    html = render_report(report, TEMPLATE_DIR, tmp_path / "camel-safe.html").read_text(
        encoding="utf-8"
    )

    for sentinel in (field_sentinel, metric_sentinel, query_sentinel):
        assert sentinel not in html
    assert "clientSecret=[" in html
    assert "accessToken" in html
    assert "accessToken=" not in html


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
    assert ".table-scroll" in html
    assert "overflow-x: auto" in html
    assert "@media (max-width: 520px)" in html
    assert "min-width: 0" in html
    assert "https://cdn" not in html
    assert "<script" not in html.lower()
    assert "<link" not in html.lower()
    assert "aria-label=\"风险分 68/100\"" in html
    assert "风险分越高表示当前市场不确定性越高" in html

    style = re.search(r"<style>(.*?)</style>", html, flags=re.DOTALL)
    assert style is not None
    overflow_owners = {
        selector.strip()
        for selector, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", style.group(1))
        if re.search(r"overflow-x\s*:", declarations)
    }
    assert overflow_owners == {".table-scroll"}
    assert "overflow-x:hidden" not in compact
    for selector, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", style.group(1)):
        if selector.strip() in {"html", "body", "html, body", ".page", "*"}:
            assert not re.search(r"overflow(?:-x)?\s*:\s*hidden", declarations)
    mobile_css = style.group(1).split("@media (max-width: 520px)", 1)[1]
    assert re.search(r"\.masthead\s*\{[^}]*display:\s*block", mobile_css)
    assert re.search(r"\.hero-row\s*\{[^}]*display:\s*block", mobile_css)
    assert re.search(r"\.risk-value\s*\{[^}]*white-space:\s*normal", mobile_css)


def test_events_without_provenance_are_visibly_unverified(tmp_path: Path) -> None:
    html = render_report(_report(), TEMPLATE_DIR, tmp_path / "events.html").read_text(
        encoding="utf-8"
    )

    assert html.count("来源未核验") == 2
