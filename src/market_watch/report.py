import os
import re
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from market_watch.models import DailyReport


_SENSITIVE_HEADER = re.compile(
    r"\b(?P<label>authorization|proxy-authorization|cookie|set-cookie)\b"
    r"\s*[:=]\s*[^\r\n]*",
    flags=re.IGNORECASE,
)
_ASSIGNMENT = re.compile(
    r"\b(?P<label>[a-z][a-z0-9_.-]*)"
    r"\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s;,&]+)",
    flags=re.IGNORECASE,
)
_POWERSHELL_ENV_ASSIGNMENT = re.compile(
    r"(?P<prefix>\$env:\s*(?P<label>[a-z][a-z0-9_.-]*)\s*=\s*)"
    r"(?:\"[^\"]*\"|'[^']*'|[^\s;,&]+)",
    flags=re.IGNORECASE,
)
_QUOTED_PROPERTY = re.compile(
    r'(?P<prefix>"(?P<label>[a-z][a-z0-9_.-]*)"\s*:\s*)'
    r'(?P<value>"(?:\\.|[^"\\])*"|[^,}\r\n]+)',
    flags=re.IGNORECASE,
)
_SENSITIVE_LABEL_SUFFIXES = (
    "api_key",
    "apikey",
    "token",
    "secret",
    "secret_access_key",
    "access_key_id",
    "password",
    "passwd",
    "authorization",
    "cookie",
    "set_cookie",
)
_CAMEL_ACRONYM_BOUNDARY = re.compile(r"(?<=[A-Z])(?=[A-Z][a-z])")
_CAMEL_WORD_BOUNDARY = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _redact_sensitive(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    if isinstance(value, Markup):
        return value
    redacted = _SENSITIVE_HEADER.sub(
        lambda match: f"{match.group('label')}=[已隐藏]", value
    )
    redacted = _POWERSHELL_ENV_ASSIGNMENT.sub(_redact_structured_assignment, redacted)
    redacted = _QUOTED_PROPERTY.sub(_redact_structured_assignment, redacted)
    return _ASSIGNMENT.sub(_redact_assignment, redacted)


def _is_sensitive_label(label: str) -> bool:
    normalized = _CAMEL_ACRONYM_BOUNDARY.sub("_", label)
    normalized = _CAMEL_WORD_BOUNDARY.sub("_", normalized)
    normalized = re.sub(r"[.\-]+", "_", normalized).lower()
    return any(
        normalized == suffix or normalized.endswith(f"_{suffix}")
        for suffix in _SENSITIVE_LABEL_SUFFIXES
    )


def _redact_sensitive_data(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[已隐藏]"
            if _is_sensitive_label(str(key))
            else _redact_sensitive_data(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_sensitive_data(item) for item in value]
    return _redact_sensitive(value)


def _redact_assignment(match: re.Match[str]) -> str:
    label = match.group("label")
    if _is_sensitive_label(label):
        return f"{label}=[已隐藏]"
    return match.group(0)


def _redact_structured_assignment(match: re.Match[str]) -> str:
    if _is_sensitive_label(match.group("label")):
        return f"{match.group('prefix')}[已隐藏]"
    return match.group(0)


def _format_datetime(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _format_date(value: date | datetime) -> str:
    return value.strftime("%Y-%m-%d")


def _safe_url(value: str | None) -> str | None:
    if not value:
        return None
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    parameter_keys = {
        key
        for parameters in (parsed.query, parsed.fragment)
        for key, _ in parse_qsl(parameters)
    }
    if any(_is_sensitive_label(key) for key in parameter_keys):
        return None
    return value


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
    environment.filters["date"] = _format_date
    environment.filters["number"] = _format_number
    environment.globals["freshness"] = _freshness
    environment.globals["safe_url"] = _safe_url
    safe_report = DailyReport.model_validate(
        _redact_sensitive_data(report.model_dump(mode="python"))
    )
    html = environment.get_template("daily_report.html.j2").render(report=safe_report)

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
