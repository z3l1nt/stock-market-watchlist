"""Shared content guardrails for research inputs and publication boundaries."""

import re
from collections.abc import Mapping, Sequence
from typing import Any


_TRADING_DIRECTIVE = re.compile(
    r"(?:^|[.!?;:]\s*)(?:buy|sell)\b(?![-\s]+side\b)"
    r"\s*(?:[,!:]\s*)?(?:now\b|the\s+(?:shares?|stock|position)\b"
    r"|[a-z][a-z0-9.-]{0,9}\b(?:\s+(?:shares?|stock|position|now)\b)?)"
    r"|\ballocate\s+(?:capital|funds?|\d)"
    r"|\b(?:increase|reduce|adjust|open|close|build|exit)\s+(?:the\s+)?position\b"
    r"|\b(?:position|allocation)\s+(?:to|at|of)\s+\d+(?:\.\d+)?%"
    r"|买入|卖出|加仓|减仓|建仓|清仓|满仓"
    r"|(?:调整|增加|降低|提高|减少|控制|建立|清空)\s*仓位"
    r"|仓位\s*(?:提高|降低|至|为)\s*\d|配置\s*\d+(?:\.\d+)?%",
    re.IGNORECASE,
)


def contains_trading_directive(text: str) -> bool:
    """Return whether text contains an actionable trading or allocation directive."""
    return _TRADING_DIRECTIVE.search(text) is not None


def contains_trading_directive_data(value: Any) -> bool:
    """Recursively inspect all strings in prepared report data."""
    if isinstance(value, str):
        return contains_trading_directive(value)
    if isinstance(value, Mapping):
        return any(
            contains_trading_directive_data(key) or contains_trading_directive_data(item)
            for key, item in value.items()
        )
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes, bytearray)):
        return any(contains_trading_directive_data(item) for item in value)
    return False
