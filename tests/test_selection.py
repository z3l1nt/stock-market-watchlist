from copy import deepcopy

import pytest

from market_watch.models import CandidateScore
from market_watch.selection import select_focus


def _score(
    symbol: str,
    quant: float,
    research: float,
    confidence: float,
    *,
    vetoed: bool = False,
) -> CandidateScore:
    return CandidateScore(
        symbol=symbol,
        quant=quant,
        research=research,
        confidence=confidence,
        vetoed=vetoed,
    )


def test_select_focus_excludes_vetoed_score_even_when_it_ranks_highest() -> None:
    scores = [
        _score("VETO", 60, 40, 1.0, vetoed=True),
        _score("ELIGIBLE", 55, 35, 0.8),
    ]

    selected = select_focus(scores)

    assert [score.symbol for score in selected] == ["ELIGIBLE"]


def test_select_focus_does_not_pad_when_fewer_than_limit_are_eligible() -> None:
    scores = [_score("A", 50, 30, 0.7), _score("B", 60, 40, 1.0, vetoed=True)]

    selected = select_focus(scores, limit=5)

    assert selected == [scores[0]]


def test_select_focus_orders_by_total_confidence_then_symbol() -> None:
    scores = [
        _score("ZETA", 45, 35, 0.8),
        _score("ALPHA", 40, 40, 0.9),
        _score("BETA", 44, 35, 1.0),
        _score("GAMMA", 40, 40, 0.9),
    ]

    selected = select_focus(scores)

    assert [score.symbol for score in selected] == ["ALPHA", "GAMMA", "ZETA", "BETA"]


@pytest.mark.parametrize("limit", [-1, 1.5, True, "2"])
def test_select_focus_rejects_invalid_limit(limit: object) -> None:
    with pytest.raises(ValueError, match="nonnegative integer"):
        select_focus([], limit=limit)  # type: ignore[arg-type]


def test_select_focus_returns_empty_for_zero_limit() -> None:
    assert select_focus([_score("A", 50, 30, 0.7)], limit=0) == []


def test_select_focus_does_not_mutate_input() -> None:
    scores = [_score("B", 40, 35, 0.8), _score("A", 45, 35, 0.9)]
    before = deepcopy(scores)

    select_focus(scores)

    assert scores == before
