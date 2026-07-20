import math

import pandas as pd
import pytest

from market_watch.quant import WEIGHTS, percentile, score_quant
from market_watch.research import ResearchScorer, build_horizons


def test_quant_score_uses_the_complete_sixty_point_budget() -> None:
    assert WEIGHTS == {
        "momentum": 18,
        "volume": 14,
        "revisions": 12,
        "value": 8,
        "risk": 8,
    }

    frame = pd.DataFrame(
        [
            {"symbol": "HIGH", "momentum": 2, "volume": 2, "revisions": 2, "value": 2, "risk": 0},
            {"symbol": "LOW", "momentum": 1, "volume": 1, "revisions": 1, "value": 1, "risk": 2},
        ]
    )

    scored = score_quant(frame)

    assert scored["quant_score"].between(0, 60).all()
    assert scored.loc[0, "quant_score"] > scored.loc[1, "quant_score"]


def test_percentile_handles_ties_missing_values_and_one_row_deterministically() -> None:
    values = pd.Series([4.0, 4.0, None])

    assert percentile(values).tolist() == [0.75, 0.75, 0.5]
    assert percentile(pd.Series([7.0])).tolist() == [0.5]


def test_quant_scoring_rejects_missing_columns_and_non_finite_facts() -> None:
    with pytest.raises(ValueError, match="missing required columns"):
        score_quant(pd.DataFrame([{"symbol": "IBM", "momentum": 1.0}]))

    invalid = pd.DataFrame(
        [
            {
                "symbol": "IBM",
                "momentum": math.inf,
                "volume": 1.0,
                "revisions": 1.0,
                "value": 1.0,
                "risk": 1.0,
            }
        ]
    )
    with pytest.raises(ValueError, match="finite"):
        score_quant(invalid)


def test_research_score_uses_the_complete_forty_point_budget_and_penalties() -> None:
    scorer = ResearchScorer()

    assert scorer.score(internal=1, external=1, quality=1) == 40.0
    assert scorer.score(internal=0.8, external=0.6, quality=0.9, conflict_penalty=-3) == 26.8
    with pytest.raises(ValueError, match="nonpositive"):
        scorer.score(internal=1, external=1, quality=1, conflict_penalty=1)
    with pytest.raises(ValueError, match="between 0 and 1"):
        scorer.score(internal=float("nan"), external=1, quality=1)


def test_horizons_are_complete_neutral_and_do_not_share_mutable_lists() -> None:
    positives = ["Momentum improved"]
    horizons = build_horizons(
        "IBM",
        positives,
        ["Valuation elevated"],
        ["Event risk"],
        ["Watch whether earnings estimates improve"],
        confidence=0.7,
    )

    assert [item.horizon for item in horizons] == ["short", "medium", "long"]
    assert all(
        item.positives and item.counterevidence and item.risks and item.invalidation
        for item in horizons
    )
    assert all(
        item.key_observations == ["Watch whether earnings estimates improve"] for item in horizons
    )
    assert all(item.confidence == 0.7 for item in horizons)
    assert all("buy" not in item.invalidation[0].lower() for item in horizons)
    positives.append("Changed after build")
    assert horizons[0].positives == ["Momentum improved"]
    horizons[0].risks.append("Unique risk")
    assert horizons[1].risks == ["Event risk"]


@pytest.mark.parametrize(
    ("field", "observation"),
    [
        ("positives", "Buy the shares now"),
        ("counterevidence", "卖出 if the catalyst fails"),
        ("risks", "Increase position after earnings"),
        ("key_observations", "调整仓位 based on volatility"),
    ],
)
def test_horizons_reject_trading_directives(field: str, observation: str) -> None:
    fields = {
        "positives": ["Momentum improved"],
        "counterevidence": ["Valuation elevated"],
        "risks": ["Event risk"],
        "key_observations": ["Watch earnings estimates"],
    }
    fields[field] = [observation]

    with pytest.raises(ValueError, match="trading directives"):
        build_horizons("IBM", **fields, confidence=0.7)


@pytest.mark.parametrize(
    "observation",
    [
        "The competitive position improved",
        "Capital allocation remains disciplined",
        "产品配置覆盖企业客户与边缘场景",
    ],
)
def test_horizons_allow_neutral_research_language(observation: str) -> None:
    horizons = build_horizons(
        "IBM",
        [observation],
        ["Valuation elevated"],
        ["Event risk"],
        ["Watch earnings estimates"],
        confidence=0.7,
    )

    assert horizons[0].positives == [observation]


def test_horizons_validate_confidence() -> None:
    with pytest.raises(ValueError, match="confidence"):
        build_horizons(
            "IBM",
            ["Momentum improved"],
            ["Valuation elevated"],
            ["Event risk"],
            ["Watch earnings estimates"],
            confidence=float("nan"),
        )
