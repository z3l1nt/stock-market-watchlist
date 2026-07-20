from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from market_watch.calendar import is_scheduled_run
from market_watch.cache import JsonCache
from market_watch.config import Settings
from market_watch.universe import filter_universe


def test_schedule_uses_halifax_weekdays() -> None:
    monday = datetime(2026, 7, 20, 9, 0, tzinfo=ZoneInfo("America/Halifax"))
    sunday = datetime(2026, 7, 19, 9, 0, tzinfo=ZoneInfo("America/Halifax"))

    assert is_scheduled_run(monday)
    assert not is_scheduled_run(sunday)


def test_schedule_skips_us_market_holiday() -> None:
    observed_independence_day = datetime(2026, 7, 3, 9, 0, tzinfo=ZoneInfo("America/Halifax"))

    assert not is_scheduled_run(observed_independence_day)


def test_schedule_rejects_naive_datetime_and_non_nine_am_run() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        is_scheduled_run(datetime(2026, 7, 20, 9, 0))

    assert not is_scheduled_run(datetime(2026, 7, 20, 10, 0, tzinfo=ZoneInfo("America/Halifax")))


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 7, 20, 9, 1, tzinfo=ZoneInfo("America/Halifax")),
    ],
)
def test_schedule_rejects_times_outside_nine_am_minute(now: datetime) -> None:
    assert not is_scheduled_run(now)


@pytest.mark.parametrize(
    "now",
    [
        datetime(2026, 7, 20, 12, 0, 59, tzinfo=UTC),
        datetime(2026, 1, 5, 13, 0, 30, tzinfo=UTC),
        datetime(2026, 7, 20, 9, 0, 0, 1, tzinfo=ZoneInfo("America/Halifax")),
    ],
)
def test_schedule_converts_to_halifax_and_accepts_the_full_minute(now: datetime) -> None:
    assert is_scheduled_run(now)


def test_universe_filters_type_price_and_liquidity() -> None:
    listings = pd.DataFrame(
        [
            {"symbol": "GOOD", "exchange": "NASDAQ", "security_type": "Common Stock"},
            {"symbol": "ADR1", "exchange": "NYSE AMERICAN", "security_type": "ADR"},
            {"symbol": "ETF1", "exchange": "NASDAQ", "security_type": "ETF"},
            {"symbol": "OTC1", "exchange": "OTC", "security_type": "Common Stock"},
            {"symbol": "LOW", "exchange": "NYSE", "security_type": "Common Stock"},
        ]
    )
    bars = pd.DataFrame(
        [
            {"symbol": "GOOD", "close": 20.0, "avg_dollar_volume_20d": 30_000_000},
            {"symbol": "ADR1", "close": 5.0, "avg_dollar_volume_20d": 20_000_000},
            {"symbol": "ETF1", "close": 20.0, "avg_dollar_volume_20d": 30_000_000},
            {"symbol": "OTC1", "close": 20.0, "avg_dollar_volume_20d": 30_000_000},
            {"symbol": "LOW", "close": 4.0, "avg_dollar_volume_20d": 30_000_000},
        ]
    )

    result = filter_universe(listings, bars, Settings())

    assert result["symbol"].tolist() == ["ADR1", "GOOD"]


def test_json_cache_round_trips_utf8_json(tmp_path: Path) -> None:
    cache = JsonCache(tmp_path / "cache")

    target = cache.put("ticker", {"name": "美股", "close": 20.0})

    assert target.read_text(encoding="utf-8")
    assert cache.get("ticker") == {"name": "美股", "close": 20.0}
    assert cache.get("missing") is None
