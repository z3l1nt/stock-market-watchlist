"""Alpha Vantage request budgeting and safe rate-limit detection."""

from collections.abc import Callable, Mapping
from datetime import date
from time import monotonic
from typing import Any

from market_watch.config import Settings


class AlphaBudgetExceeded(RuntimeError):
    """Raised when an Alpha request cannot be safely made."""


class AlphaBudget:
    """Reserve Alpha requests without sleeping or making network calls."""

    def __init__(
        self,
        daily_limit: int = 25,
        min_interval_seconds: float = 1.0,
        *,
        clock: Callable[[], float] = monotonic,
        today: Callable[[], date] = date.today,
    ) -> None:
        if daily_limit < 1 or daily_limit > 25:
            raise ValueError("daily_limit must be between 1 and 25")
        if min_interval_seconds < 0:
            raise ValueError("min_interval_seconds cannot be negative")
        self.daily_limit = daily_limit
        self.min_interval_seconds = min_interval_seconds
        self._clock = clock
        self._today = today
        self._day: date | None = None
        self._usage = 0
        self._last_reservation: float | None = None

    @classmethod
    def from_settings(cls, settings: Settings) -> "AlphaBudget":
        """Build the runtime budget from the validated application ceiling."""
        return cls(daily_limit=settings.alpha_daily_budget)

    @property
    def usage(self) -> int:
        """Number of requests reserved for the current day."""
        self._reset_if_new_day()
        return self._usage

    def reserve(self) -> None:
        """Atomically reserve one request or raise a named budget error."""
        self._reset_if_new_day()
        if self._usage >= self.daily_limit:
            raise AlphaBudgetExceeded("Alpha daily limit reached")
        now = self._clock()
        if self._last_reservation is not None and now - self._last_reservation < self.min_interval_seconds:
            raise AlphaBudgetExceeded("Alpha minimum interval has not elapsed")
        self._usage += 1
        self._last_reservation = now

    def _reset_if_new_day(self) -> None:
        current_day = self._today()
        if self._day != current_day:
            self._day = current_day
            self._usage = 0
            self._last_reservation = None


def check_alpha_response(payload: Mapping[str, Any]) -> Mapping[str, Any]:
    """Reject Alpha's rate-limit payload shape without echoing provider text."""
    if "Note" in payload or "Information" in payload:
        raise AlphaBudgetExceeded("Alpha provider rate limit reached")
    return payload
