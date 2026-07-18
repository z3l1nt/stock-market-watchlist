from collections.abc import Sequence

from market_watch.models import CandidateScore


def select_focus(scores: Sequence[CandidateScore], limit: int = 5) -> list[CandidateScore]:
    """Return the highest-ranked eligible scores, never including vetoed candidates."""
    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
        raise ValueError("limit must be a nonnegative integer")
    if limit == 0:
        return []

    eligible = (score for score in scores if not score.vetoed)
    return sorted(eligible, key=lambda score: (-score.total, -score.confidence, score.symbol))[:limit]
