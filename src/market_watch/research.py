"""Research-sleeve scoring and neutral, multi-horizon research views."""

import math
from collections.abc import Sequence

from market_watch.models import HorizonView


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
    return copied


def build_horizons(
    symbol: str,
    positives: Sequence[str],
    counterevidence: Sequence[str],
    risks: Sequence[str],
) -> list[HorizonView]:
    """Build the required neutral short, medium, and long research horizons."""
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("symbol must be non-empty")

    positive_items = _copy_observations(positives, "positives")
    counter_items = _copy_observations(counterevidence, "counterevidence")
    risk_items = _copy_observations(risks, "risks")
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
        )
        for horizon in ("short", "medium", "long")
    ]
