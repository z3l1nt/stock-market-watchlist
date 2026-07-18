from datetime import date

import httpx
import pandas as pd
import pytest

from market_watch.providers.base import ProviderError
from market_watch.providers.free import NasdaqTraderProvider, YahooBatchProvider, parse_nasdaq_trader
from market_watch.providers.macro import FredProvider, parse_fred_observations


NASDAQ_ROWS = """Symbol|Security Name|Market Category|ETF|Test Issue|Financial Status|Round Lot Size\nAAPL|Apple Inc. - Common Stock|Q|N|N|N|100\nSPY|SPDR S&P 500 ETF Trust|G|Y|N|N|100\nFile Creation Time: 07182026|\n"""
OTHER_ROWS = """ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\nIBM|International Business Machines Corporation|N|IBM|N|100|N|IBM\nFile Creation Time: 07182026|\n"""


def test_parser_normalizes_nasdaq_and_other_symbols_and_removes_footer() -> None:
    nasdaq = parse_nasdaq_trader(NASDAQ_ROWS, exchange="NASDAQ")
    other = parse_nasdaq_trader(OTHER_ROWS, exchange="NYSE")

    assert nasdaq.to_dict("records") == [
        {"symbol": "AAPL", "exchange": "NASDAQ", "security_type": "Common Stock"},
        {"symbol": "SPY", "exchange": "NASDAQ", "security_type": "ETF"},
    ]
    assert other.to_dict("records") == [
        {"symbol": "IBM", "exchange": "NYSE", "security_type": "Common Stock"}
    ]


def test_nasdaq_provider_fetches_both_official_directories() -> None:
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return httpx.Response(200, text=NASDAQ_ROWS if "nasdaqlisted" in str(request.url) else OTHER_ROWS)

    provider = NasdaqTraderProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))

    result = provider.fetch_listings()

    assert result["symbol"].tolist() == ["AAPL", "IBM", "SPY"]
    assert requested == [
        "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
        "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
    ]


def test_nasdaq_provider_exposes_non_200_with_provider_name() -> None:
    provider = NasdaqTraderProvider(
        client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(503)))
    )

    with pytest.raises(ProviderError, match="nasdaq.*503"):
        provider.fetch_listings()


def test_nasdaq_provider_wraps_transport_errors_with_provider_name() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    provider = NasdaqTraderProvider(client=httpx.Client(transport=httpx.MockTransport(handler)))

    with pytest.raises(ProviderError, match="nasdaq_trader.*transport error"):
        provider.fetch_listings()


def test_yahoo_batch_returns_nonempty_download() -> None:
    class Ticker:
        def history(self, **_: object) -> pd.DataFrame:
            return pd.DataFrame({"Close": [10.0]}, index=pd.to_datetime(["2026-07-17"]))

    provider = YahooBatchProvider(downloader=lambda *_args, **_kwargs: Ticker().history())

    result = provider.fetch_daily(["AAPL"])

    assert result["Close"].iloc[0] == 10.0


def test_yahoo_batch_raises_when_provider_returns_no_rows() -> None:
    class Ticker:
        def history(self, **_: object) -> pd.DataFrame:
            return pd.DataFrame()

    with pytest.raises(ProviderError, match="yahoo.*empty"):
        YahooBatchProvider(downloader=lambda *_args, **_kwargs: Ticker().history()).fetch_daily(["AAPL"])


def test_fred_parser_drops_missing_and_sorts_numeric_observations() -> None:
    series = parse_fred_observations(
        {"observations": [{"date": "2026-01-02", "value": "2.5"}, {"date": "2026-01-01", "value": "."}, {"date": "2026-01-03", "value": "3.0"}]}
    )

    assert series.to_dict() == {pd.Timestamp("2026-01-02"): 2.5, pd.Timestamp("2026-01-03"): 3.0}
    assert pd.api.types.is_numeric_dtype(series)


def test_fred_provider_exposes_source_failure() -> None:
    provider = FredProvider(client=httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(500))))

    with pytest.raises(ProviderError, match="fred.*500"):
        provider.fetch_series("DFF", observation_start=date(2026, 1, 1), observation_end=date(2026, 1, 2))
