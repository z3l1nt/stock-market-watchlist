"""Deterministic cross-sectional scoring for the 60-point quantitative sleeve."""

from collections.abc import Iterable

import numpy as np
import pandas as pd


WEIGHTS = {
    "momentum": 18,
    "volume": 14,
    "revisions": 12,
    "value": 8,
    "risk": 8,
}


def _as_numeric(values: pd.Series, field: str) -> pd.Series:
    numeric = pd.to_numeric(values, errors="raise")
    if not np.isfinite(numeric.dropna()).all():
        raise ValueError(f"{field} values must be finite")
    return numeric.astype(float)


def percentile(series: pd.Series) -> pd.Series:
    """Return neutral, reproducible percentiles for a cross-sectional factor.

    Tied values receive their average rank. Missing observations and a universe
    with only one observation are neutral (0.5), rather than being treated as
    favourable or unfavourable facts.
    """
    numeric = _as_numeric(series, "factor")
    result = pd.Series(0.5, index=numeric.index, dtype=float)
    observed = numeric.dropna()
    if len(observed) > 1:
        result.loc[observed.index] = observed.rank(pct=True, method="average")
    return result


def _missing_columns(columns: Iterable[str]) -> list[str]:
    return [column for column in ("symbol", *WEIGHTS) if column not in columns]


def score_quant(frame: pd.DataFrame) -> pd.DataFrame:
    """Score standardized market facts on the fixed 60-point quant budget."""
    missing = _missing_columns(frame.columns)
    if missing:
        joined = ", ".join(missing)
        raise ValueError(f"missing required columns: {joined}")

    result = frame.copy()
    score = pd.Series(0.0, index=result.index, dtype=float)
    for field, weight in WEIGHTS.items():
        factor = _as_numeric(result[field], field)
        if field == "risk":
            factor = -factor
        score += percentile(factor) * weight

    result["quant_score"] = np.clip(score, 0, sum(WEIGHTS.values())).round(2)
    return result
