"""End-to-end report orchestration with safe degradation and publication."""

import os
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from market_watch.config import Settings
from market_watch.guardrails import contains_trading_directive_data
from market_watch.models import DailyReport, Evidence, MarketSnapshot, StockResearch, UpcomingEvent
from market_watch.report import _redact_sensitive, _safe_url, render_report


class ReportProviders(Protocol):
    def build_report_data(self) -> DailyReport | dict[str, Any]: ...


class ReportOutputError(RuntimeError):
    """A rendered report is missing or unsafe to publish."""


class ReportPublicationError(ValueError):
    """A prepared report is structurally valid but unsafe or stale to publish."""


Verifier = Callable[[DailyReport], DailyReport | None]
_REQUIRED_HTML = ("<!doctype html>", 'class="disclaimer"', "</html>")
_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates"
_MAX_PUBLICATION_AGE = timedelta(hours=4)
_MAX_CLOCK_SKEW = timedelta(minutes=5)


def _current_time(settings: Settings) -> datetime:
    return datetime.now(ZoneInfo(settings.timezone))


def _safe_reason(exc: Exception) -> str:
    reason = str(exc).strip() or type(exc).__name__
    return str(_redact_sensitive(reason))


def _run_verifier(report: DailyReport, verifier: object | None) -> DailyReport:
    if verifier is None:
        return report
    verify = getattr(verifier, "verify", None)
    if callable(verify):
        result = verify(report)
    elif callable(verifier):
        result = verifier(report)
    else:
        raise TypeError("verifier must be callable or expose verify(report)")
    if result is False:
        raise ValueError("report verification was rejected")
    if result is None or result is True:
        return report
    return DailyReport.model_validate(result)


def _degraded_report(now: datetime, exc: Exception) -> DailyReport:
    reason = _safe_reason(exc)
    timestamp = now.isoformat(timespec="seconds")
    return DailyReport(
        generated_at=now,
        market=MarketSnapshot(
            generated_at=now,
            regime="Data degraded",
            risk_score=50,
            metrics={},
            evidence=[],
        ),
        top_candidates=[],
        focus=[],
        watchlist=[],
        degraded_sources=[f"Daily pipeline degraded at timestamp={timestamp}: {reason}"],
        report_date=now.date(),
        report_status="degraded",
        market_thesis="Source or verification data was unavailable; no directional conclusion was produced.",
    )


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ReportPublicationError(f"{label} must be timezone-aware")


def _validate_evidence_provenance(item: Evidence, label: str) -> None:
    if not all((item.claim.strip(), item.value.strip(), item.source.strip(), item.backend.strip())):
        raise ReportPublicationError(f"{label} is missing required provenance text")
    _require_aware(item.observed_at, f"{label}.observed_at")
    if item.retrieved_at is None:
        raise ReportPublicationError(f"{label}.retrieved_at is required")
    _require_aware(item.retrieved_at, f"{label}.retrieved_at")


def _validate_event_provenance(item: UpcomingEvent, label: str) -> None:
    if not item.source.strip() or not item.backend.strip():
        raise ReportPublicationError(f"{label} is missing required provenance text")
    if item.observed_at is None or item.retrieved_at is None:
        raise ReportPublicationError(f"{label} is missing required provenance timestamps")
    _require_aware(item.observed_at, f"{label}.observed_at")
    _require_aware(item.retrieved_at, f"{label}.retrieved_at")


def _validate_stock(stock: StockResearch, label: str, *, require_evidence: bool) -> None:
    if stock.symbol != stock.score.symbol:
        raise ReportPublicationError(f"{label} stock and score symbols differ")
    if require_evidence and not stock.evidence:
        raise ReportPublicationError(f"{label} requires evidence")
    for index, item in enumerate(stock.evidence):
        _validate_evidence_provenance(item, f"{label}.evidence[{index}]")
    for index, conflict in enumerate(stock.conflicts):
        if conflict.left.value == conflict.right.value:
            raise ReportPublicationError(f"{label}.conflicts[{index}] has no differing value")
        if conflict.score_impact >= 0:
            raise ReportPublicationError(f"{label}.conflicts[{index}] score impact must be negative")
        if conflict.confidence_impact is not None and conflict.confidence_impact >= 0:
            raise ReportPublicationError(
                f"{label}.conflicts[{index}] confidence impact must be negative"
            )
        if not conflict.likely_cause.strip() or not (conflict.adopted_value or "").strip():
            raise ReportPublicationError(
                f"{label}.conflicts[{index}] requires a cause and adopted convention"
            )
        if _safe_url(conflict.left.url) is None or _safe_url(conflict.right.url) is None:
            raise ReportPublicationError(
                f"{label}.conflicts[{index}] requires two safe http(s) source URLs"
            )
        _validate_evidence_provenance(conflict.left, f"{label}.conflicts[{index}].left")
        _validate_evidence_provenance(conflict.right, f"{label}.conflicts[{index}].right")


def validate_report_publication(
    report: DailyReport,
    settings: Settings,
    *,
    as_of: date | None,
    now: datetime,
) -> DailyReport:
    """Validate report-domain invariants before any output file is rendered."""
    if contains_trading_directive_data(report.model_dump(mode="python")):
        raise ReportPublicationError("prepared report contains a trading directive")
    _require_aware(now, "publication time")
    _require_aware(report.generated_at, "generated_at")
    _require_aware(report.market.generated_at, "market.generated_at")
    timezone = ZoneInfo(settings.timezone)
    expected_date = as_of or now.astimezone(timezone).date()
    generated_date = report.generated_at.astimezone(timezone).date()
    declared_date = report.report_date or generated_date
    if declared_date != generated_date:
        raise ReportPublicationError("report_date does not match generated_at")
    if declared_date != expected_date:
        raise ReportPublicationError("prepared report date does not match requested as_of")
    if as_of is None:
        age = now - report.generated_at.astimezone(now.tzinfo)
        if age > _MAX_PUBLICATION_AGE or age < -_MAX_CLOCK_SKEW:
            raise ReportPublicationError("prepared report is stale or future-dated")
    market_age = report.generated_at - report.market.generated_at.astimezone(
        report.generated_at.tzinfo
    )
    if market_age > _MAX_PUBLICATION_AGE or market_age < -_MAX_CLOCK_SKEW:
        raise ReportPublicationError("market snapshot is stale or future-dated")

    status = report.report_status
    if status == "normal":
        if report.market_closed or report.degraded_sources:
            raise ReportPublicationError("normal reports cannot be closed or degraded")
    elif status == "degraded":
        if report.market_closed or not report.degraded_sources:
            raise ReportPublicationError("degraded reports require a degradation reason")
    elif not report.market_closed or not (report.closure_reason or "").strip():
        raise ReportPublicationError("closed reports require market_closed and a closure reason")
    elif report.top_candidates or report.focus:
        raise ReportPublicationError("closed reports cannot contain session candidates or focus")

    focus_symbols = [stock.symbol for stock in report.focus]
    normalized_focus = {symbol.strip().casefold() for symbol in focus_symbols}
    if len(focus_symbols) > 5 or len(normalized_focus) != len(focus_symbols):
        raise ReportPublicationError("focus must contain at most five unique symbols")
    if any(stock.score.vetoed for stock in report.focus):
        raise ReportPublicationError("vetoed symbols cannot appear in focus")
    if status == "normal" and tuple(stock.symbol for stock in report.watchlist) != settings.watchlist:
        raise ReportPublicationError("normal report watchlist does not match the fixed watchlist")

    has_analysis = bool(report.market.evidence or report.focus or report.watchlist)
    require_evidence = status == "normal" or has_analysis
    if require_evidence and not report.market.evidence:
        raise ReportPublicationError("market evidence is required")
    for index, item in enumerate(report.market.evidence):
        _validate_evidence_provenance(item, f"market.evidence[{index}]")
    for collection_name, stocks in (("focus", report.focus), ("watchlist", report.watchlist)):
        for index, stock in enumerate(stocks):
            _validate_stock(stock, f"{collection_name}[{index}]", require_evidence=require_evidence)
    for collection_name, events in (
        ("economic_events", report.economic_events),
        ("earnings_events", report.earnings_events),
        ("company_events", report.company_events),
    ):
        if require_evidence:
            for index, item in enumerate(events):
                _validate_event_provenance(item, f"{collection_name}[{index}]")
    return report.model_copy(update={"report_date": declared_date})


def validate_report_output(path: Path) -> Path:
    """Return *path* when it is a nonblank report containing mandatory disclosures."""
    path = Path(path)
    if not path.is_file():
        raise ReportOutputError(f"report output does not exist: {path}")
    try:
        html = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ReportOutputError("report output could not be read") from exc
    if not html.strip():
        raise ReportOutputError("report output is blank")
    if any(marker not in html for marker in _REQUIRED_HTML):
        raise ReportOutputError("report output is missing required content")
    return path


def run_daily(
    settings: Settings,
    providers: ReportProviders,
    verifier: object | None,
    *,
    as_of: date | None = None,
) -> Path:
    """Build, verify, render, validate, and atomically publish the daily report."""
    now = _current_time(settings)
    report_date = as_of or now.date()
    try:
        prepared = providers.build_report_data()
    except ReportPublicationError:
        raise
    except Exception as exc:
        report = _degraded_report(now, exc)
    else:
        try:
            report = DailyReport.model_validate(prepared)
        except ValidationError as exc:
            raise ReportPublicationError("prepared report failed DailyReport validation") from exc
        try:
            report = _run_verifier(report, verifier)
        except ValidationError as exc:
            raise ReportPublicationError("verified report failed DailyReport validation") from exc
        except Exception as exc:
            report = _degraded_report(now, exc)
    report = validate_report_publication(report, settings, as_of=as_of, now=now)

    output = Path(settings.output_dir) / report_date.isoformat() / "report.html"
    candidate = output.with_name(f".{output.name}.{uuid4().hex}.candidate")
    try:
        rendered = render_report(report, _TEMPLATE_DIR, candidate)
        validate_report_output(rendered)
        output.parent.mkdir(parents=True, exist_ok=True)
        os.replace(rendered, output)
    finally:
        candidate.unlink(missing_ok=True)
    return validate_report_output(output)
