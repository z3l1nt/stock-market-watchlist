from collections.abc import Mapping
from datetime import date

import httpx
import pandas as pd

from market_watch.providers.base import ProviderError


def parse_fred_observations(payload: Mapping[str, object]) -> pd.Series:
    """Return chronological, numeric FRED observations without missing values."""
    if "observations" not in payload:
        raise ValueError("FRED response does not contain observations")
    observations = payload["observations"]
    if not isinstance(observations, list):
        raise ValueError("FRED observations must be a list")
    values: dict[pd.Timestamp, float] = {}
    for row in observations:
        if not isinstance(row, Mapping) or row.get("value") == ".":
            continue
        values[pd.Timestamp(str(row["date"]))] = float(str(row["value"]))
    return pd.Series(values, dtype="float64").sort_index()


class FredProvider:
    URL = "https://api.stlouisfed.org/fred/series/observations"

    def __init__(
        self,
        api_key: str | None = None,
        client: httpx.Client | None = None,
        timeout: float = 30.0,
    ) -> None:
        self.api_key = api_key
        self._client = client
        self.timeout = timeout

    def fetch_series(
        self,
        series_id: str,
        observation_start: date | None = None,
        observation_end: date | None = None,
    ) -> pd.Series:
        params = {"series_id": series_id, "file_type": "json"}
        if self.api_key:
            params["api_key"] = self.api_key
        if observation_start:
            params["observation_start"] = observation_start.isoformat()
        if observation_end:
            params["observation_end"] = observation_end.isoformat()

        client = self._client or httpx.Client(timeout=self.timeout, follow_redirects=True)
        try:
            try:
                response = client.get(self.URL, params=params)
            except httpx.HTTPError as exc:
                raise ProviderError("fred", f"transport error: {exc}") from exc
            if response.status_code != httpx.codes.OK:
                raise ProviderError("fred", f"HTTP {response.status_code}")
            try:
                return parse_fred_observations(response.json())
            except (TypeError, ValueError, KeyError) as exc:
                raise ProviderError("fred", f"invalid response: {exc}") from exc
        finally:
            if self._client is None:
                client.close()
