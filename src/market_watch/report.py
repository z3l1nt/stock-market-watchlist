import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from market_watch.models import DailyReport


_SENSITIVE_ASSIGNMENT = re.compile(
    r"\b(api[_-]?key|access[_-]?token|authorization|cookie|set-cookie)\b"
    r"\s*[:=]\s*(?:bearer\s+)?(?:\"[^\"]*\"|'[^']*'|[^\s;,]+)",
    flags=re.IGNORECASE,
)


def _redact_sensitive(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    redacted = _SENSITIVE_ASSIGNMENT.sub(
        lambda match: f"{match.group(1)}=[已隐藏]", str(value)
    )
    return Markup(redacted) if isinstance(value, Markup) else redacted


def _format_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _freshness(value: datetime, generated_at: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    if generated_at.tzinfo is None:
        generated_at = generated_at.replace(tzinfo=timezone.utc)
    age_minutes = max(0, int((generated_at - value).total_seconds() // 60))
    if age_minutes <= 30:
        status = "最新"
    elif age_minutes <= 240:
        status = "延迟"
    else:
        status = "过期"
    if age_minutes < 60:
        age = f"{age_minutes} 分钟前"
    else:
        age = f"{age_minutes // 60} 小时前"
    return f"{age} · {status}"


def _format_number(value: float | int) -> str:
    number = float(value)
    if number.is_integer():
        return str(int(number))
    return f"{number:.2f}".rstrip("0").rstrip(".")


def render_report(report: DailyReport, template_dir: Path, output: Path) -> Path:
    """Render *report* to a UTF-8 HTML file and atomically replace *output*."""
    template_dir = Path(template_dir)
    output = Path(output)
    environment = Environment(
        loader=FileSystemLoader(template_dir),
        autoescape=select_autoescape(
            enabled_extensions=("html", "htm", "xml", "j2"),
            default_for_string=True,
        ),
        finalize=_redact_sensitive,
    )
    environment.filters["datetime"] = _format_datetime
    environment.filters["number"] = _format_number
    environment.globals["freshness"] = _freshness
    html = environment.get_template("daily_report.html.j2").render(report=report)

    output.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",
            prefix=f".{output.name}.",
            suffix=".tmp",
            dir=output.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(html)
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, output)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return output
