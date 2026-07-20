"""Research-sleeve scoring and neutral, multi-horizon research views."""

import math
import re
from collections.abc import Sequence

from market_watch.models import HorizonView


_TRADING_DIRECTIVE = re.compile(
    r"^\s*(?:buy|sell|allocate)\b"
    r"|\b(?:buy|sell)\s+(?:the\s+)?(?:shares?|stock|position)\b"
    r"|\ballocate\s+(?:capital|funds?|\d)"
    r"|\b(?:increase|reduce|adjust|open|close|build|exit)\s+(?:the\s+)?position\b"
    r"|\b(?:position|allocation)\s+(?:to|at|of)\s+\d+(?:\.\d+)?%"
    r"|买入|卖出|加仓|减仓|建仓|清仓|满仓"
    r"|(?:调整|增加|降低|提高|减少|控制|建立|清空)\s*仓位"
    r"|仓位\s*(?:提高|降低|至|为)\s*\d|配置\s*\d+(?:\.\d+)?%",
    re.IGNORECASE,
)


class ResearchScorer:
    """Apply the fixed 40-point fundamental and event-validation budget."""

    _WEIGHTS = {"internal": 20, "external": 14, "quality": 6}

    @staticmethod
    def _validated_component(name: str, value: float) -> float:
        if (
            not isinstance(value, (int, float))
            or isinstance(value, bool)
            or not math.isfinite(value)
        ):
            raise ValueError(f"{name} must be a finite number between 0 and 1")
        if not 0 <= value <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
        return float(value)

    def score(
        self,
        internal: float,
        external: float,
        quality: float,
        conflict_penalty: float = 0,
    ) -> float:
        """Return the bounded research score; unresolved conflicts only deduct."""
        components = {
            "internal": self._validated_component("internal", internal),
            "external": self._validated_component("external", external),
            "quality": self._validated_component("quality", quality),
        }
        if (
            not isinstance(conflict_penalty, (int, float))
            or isinstance(conflict_penalty, bool)
            or not math.isfinite(conflict_penalty)
        ):
            raise ValueError("conflict_penalty must be a finite nonpositive number")
        if conflict_penalty > 0:
            raise ValueError("conflict_penalty must be nonpositive")

        raw = sum(components[name] * weight for name, weight in self._WEIGHTS.items())
        return round(min(40.0, max(0.0, raw + float(conflict_penalty))), 2)


def _copy_observations(observations: Sequence[str], name: str) -> list[str]:
    if isinstance(observations, (str, bytes)):
        raise ValueError(f"{name} must be a sequence of observations, not text")
    copied = list(observations)
    if not all(isinstance(item, str) and item.strip() for item in copied):
        raise ValueError(f"{name} must contain non-empty text observations")
    if any(_TRADING_DIRECTIVE.search(item) for item in copied):
        raise ValueError(f"{name} must not contain trading directives")
    return copied


def _validated_confidence(confidence: float) -> float:
    if (
        not isinstance(confidence, (int, float))
        or isinstance(confidence, bool)
        or not math.isfinite(confidence)
        or not 0 <= confidence <= 1
    ):
        raise ValueError("confidence must be a finite number between 0 and 1")
    return float(confidence)


def build_horizons(
    symbol: str,
    positives: Sequence[str],
    counterevidence: Sequence[str],
    risks: Sequence[str],
    key_observations: Sequence[str],
    confidence: float,
) -> list[HorizonView]:
    """Build the required neutral short, medium, and long research horizons."""
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be non-empty")

    positive_items = _copy_observations(positives, "positives")
    counter_items = _copy_observations(counterevidence, "counterevidence")
    risk_items = _copy_observations(risks, "risks")
    observation_items = _copy_observations(key_observations, "key_observations")
    validated_confidence = _validated_confidence(confidence)
    invalidation = [
        f"{symbol.strip()} key drivers fail to materialize or a material data conflict remains unresolved."
    ]
    return [
        HorizonView(
            horizon=horizon,
            positives=positive_items.copy(),
            counterevidence=counter_items.copy(),
            risks=risk_items.copy(),
            invalidation=invalidation.copy(),
            key_observations=observation_items.copy(),
            confidence=validated_confidence,
        )
        for horizon in ("short", "medium", "long")
    ]
