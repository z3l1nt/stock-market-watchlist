"""End-to-end report orchestration with safe degradation and publication."""

import os
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from market_watch.config import Settings
from market_watch.models import DailyReport, MarketSnapshot
from market_watch.report import _redact_sensitive, render_report


class ReportProviders(Protocol):
    def build_report_data(self) -> DailyReport | dict[str, Any]: ...


class ReportOutputError(RuntimeError):
    """A rendered report is missing or unsafe to publish."""


Verifier = Callable[[DailyReport], DailyReport | None]
_REQUIRED_HTML = ("<!doctype html>", 'class="disclaimer"', "</html>")
_TEMPLATE_DIR = Path(__file__).resolve().parents[2] / "templates"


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
        market_thesis="Source or verification data was unavailable; no directional conclusion was produced.",
    )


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
        report = DailyReport.model_validate(providers.build_report_data())
        report = _run_verifier(report, verifier)
    except ValidationError:
        report = _degraded_report(now, ValueError("DailyReport validation failed"))
    except Exception as exc:
        report = _degraded_report(now, exc)
    report = report.model_copy(update={"report_date": report_date})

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
