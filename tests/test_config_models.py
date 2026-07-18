from market_watch.config import Settings
from market_watch.models import CandidateScore


def test_default_weights_and_watchlist() -> None:
    settings = Settings()

    assert settings.weights.quant == 60
    assert settings.weights.research == 40
    assert settings.watchlist == (
        "INTC",
        "OUST",
        "MRVL",
        "SYM",
        "GLW",
        "VRT",
        "NVDA",
        "TSM",
        "SPCX",
        "CGNX",
        "IBM",
        "CBRS",
    )
    assert settings.alpha_daily_budget == 25


def test_candidate_total_is_derived_and_bounded() -> None:
    score = CandidateScore(symbol="IBM", quant=51.0, research=31.0, confidence=0.8)

    assert score.total == 82.0
