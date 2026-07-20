"""Command-line entry point for prepared daily-report publication."""

import json
from datetime import date
from pathlib import Path

import typer
from pydantic import ValidationError

from market_watch.config import Settings
from market_watch.models import DailyReport
from market_watch.pipeline import ReportPublicationError, run_daily, validate_report_output
from market_watch.report import _redact_sensitive, _redact_sensitive_data


app = typer.Typer(no_args_is_help=True)


@app.callback()
def main() -> None:
    """Publish prepared US market-watch reports."""


class PreparedReportError(ReportPublicationError):
    """Prepared JSON is unavailable or violates the automation contract."""


class RuntimeProviders:
    """Load the validated JSON contract prepared by the Codex automation."""

    def __init__(self, prepared_report: Path = Path("data/cache/daily_report.json")) -> None:
        self.prepared_report = Path(prepared_report)

    def build_report_data(self) -> DailyReport:
        if not self.prepared_report.is_file():
            raise PreparedReportError(
                "data/cache/daily_report.json is missing; the Codex automation must prepare it"
            )
        try:
            raw = self.prepared_report.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise PreparedReportError("prepared report could not be read") from exc
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise PreparedReportError("prepared report contains malformed JSON") from exc
        if _redact_sensitive_data(payload) != payload:
            raise PreparedReportError("prepared report contains sensitive data and was refused")
        try:
            return DailyReport.model_validate(payload)
        except ValidationError as exc:
            raise PreparedReportError(
                "prepared report does not match the DailyReport contract"
            ) from exc


def _parse_as_of(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise typer.BadParameter("must use YYYY-MM-DD", param_hint="--as-of") from exc


@app.command()
def run(
    as_of: str | None = typer.Option(None, "--as-of", help="Report date in YYYY-MM-DD."),
) -> None:
    """Publish a validated prepared report, degrading recoverable input failures."""
    parsed_date = _parse_as_of(as_of)
    settings = Settings()
    providers = RuntimeProviders(Path(settings.cache_dir) / "daily_report.json")
    try:
        target = run_daily(settings, providers, verifier=None, as_of=parsed_date)
        target = validate_report_output(target).resolve(strict=True)
    except Exception as exc:
        reason = str(_redact_sensitive(str(exc).strip() or type(exc).__name__))
        typer.echo(f"Daily run failed: {reason}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(str(target))


if __name__ == "__main__":
    app()
