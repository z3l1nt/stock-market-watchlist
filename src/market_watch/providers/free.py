from collections.abc import Callable
from io import StringIO

import httpx
import pandas as pd
import yfinance as yf

from market_watch.providers.base import ProviderError


_EXCHANGE_CODES = {
    "A": "NYSE AMERICAN",
    "N": "NYSE",
    "P": "NYSE ARCA",
    "V": "IEX",
    "Z": "CBOE BZX",
}
_EXCLUDED_NAME_PATTERN = (
    r"\b(?:WARRANTS?|RIGHTS?|UNITS?|PREFERRED|PREFERENCE|FUNDS?|ETF|"
    r"NOTES?|BONDS?|DEBENTURES?|BLANK[ -]CHECK|SPAC|SPECIAL PURPOSE ACQUISITION|"
    r"ACQUISITION\s+(?:CORP(?:ORATION)?|CO(?:MPANY)?|LTD))\b"
)


def parse_nasdaq_trader(text: str, exchange: str) -> pd.DataFrame:
    """Convert a Nasdaq Trader symbol directory into normalized listing records."""
    rows = [
        line
        for line in text.splitlines()
        if "|" in line and not line.lstrip().startswith("File Creation Time")
    ]
    if len(rows) < 2:
        return pd.DataFrame(columns=["symbol", "exchange", "security_type"])

    try:
        raw = pd.read_csv(StringIO("\n".join(rows)), sep="|", dtype=str).fillna("")
        symbol_col = "Symbol" if "Symbol" in raw.columns else "ACT Symbol"
        if symbol_col not in raw.columns:
            raise ValueError("Nasdaq Trader directory does not contain a symbol column")

        symbols = raw[symbol_col].str.strip().str.upper()
        exchanges = pd.Series(exchange, index=raw.index, dtype="object")
        if "Exchange" in raw.columns:
            codes = raw["Exchange"].str.strip().str.upper()
            exchanges = codes.map(lambda code: _EXCHANGE_CODES.get(code, f"UNKNOWN:{code or 'MISSING'}"))

        names = raw.get("Security Name", pd.Series("", index=raw.index)).str.upper()
        is_etf = raw.get("ETF", pd.Series("N", index=raw.index)).str.strip().str.upper().eq("Y")
        is_test_issue = (
            raw.get("Test Issue", pd.Series("N", index=raw.index))
            .str.strip()
            .str.upper()
            .eq("Y")
        )
        excluded = is_etf | is_test_issue | names.str.contains(_EXCLUDED_NAME_PATTERN)
        is_adr = names.str.contains(
            r"\bADR\b|AMERICAN DEPOSITARY|DEPOSITARY (?:SHARES|RECEIPTS?)"
        ) & ~excluded
        is_common_stock = names.str.contains("COMMON STOCK") & ~excluded
        security_type = pd.Series("Other", index=raw.index)
        security_type = security_type.mask(is_common_stock, "Common Stock").mask(is_adr, "ADR")
        security_type = security_type.mask(is_etf, "ETF")
        return pd.DataFrame(
            {"symbol": symbols, "exchange": exchanges, "security_type": security_type}
        ).loc[lambda frame: frame["symbol"].ne("")].reset_index(drop=True)
    except (KeyError, TypeError, ValueError, pd.errors.ParserError) as exc:
        raise ProviderError("nasdaq_trader", f"invalid directory: {exc}") from exc


class NasdaqTraderProvider:
    URLS = {
        "NASDAQ": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
        "NYSE": "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
    }

    def __init__(self, client: httpx.Client | None = None, timeout: float = 30.0) -> None:
        self._client = client
        self.timeout = timeout

    def fetch_listings(self) -> pd.DataFrame:
        client = self._client or httpx.Client(timeout=self.timeout, follow_redirects=True)
        try:
            frames = []
            for exchange, url in self.URLS.items():
                try:
                    response = client.get(url)
                except httpx.HTTPError as exc:
                    raise ProviderError("nasdaq_trader", f"transport error: {exc}") from exc
                if response.status_code != httpx.codes.OK:
                    raise ProviderError("nasdaq_trader", f"HTTP {response.status_code}")
                frames.append(parse_nasdaq_trader(response.text, exchange))
            return pd.concat(frames, ignore_index=True).sort_values("symbol").reset_index(drop=True)
        finally:
            if self._client is None:
                client.close()


class YahooBatchProvider:
    def __init__(self, downloader: Callable[..., pd.DataFrame] = yf.download) -> None:
        self._downloader = downloader

    def fetch_daily(self, symbols: list[str], period: str = "1y") -> pd.DataFrame:
        if not symbols:
            return pd.DataFrame()
        try:
            frame = self._downloader(symbols, period=period, group_by="ticker", threads=True, progress=False)
        except Exception as exc:
            raise ProviderError("yahoo", f"transport error: {exc}") from exc
        if frame.empty:
            raise ProviderError("yahoo", "empty daily response")
        return frame
