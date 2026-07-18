import pandas as pd

from market_watch.config import Settings


ALLOWED_TYPES = {"Common Stock", "ADR"}
ALLOWED_EXCHANGES = {"NASDAQ", "NYSE", "NYSE AMERICAN"}


def filter_universe(
    listings: pd.DataFrame, bars: pd.DataFrame, settings: Settings
) -> pd.DataFrame:
    merged = listings.merge(bars, on="symbol", how="inner")
    keep = (
        merged["exchange"].str.upper().isin(ALLOWED_EXCHANGES)
        & merged["security_type"].isin(ALLOWED_TYPES)
        & merged["close"].ge(settings.min_price)
        & merged["avg_dollar_volume_20d"].ge(settings.min_avg_dollar_volume_20d)
    )
    return merged.loc[keep].sort_values("symbol").reset_index(drop=True)
