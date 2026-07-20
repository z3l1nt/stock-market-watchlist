from datetime import datetime
from zoneinfo import ZoneInfo

import exchange_calendars as xcals
import pandas as pd


_HALIFAX = ZoneInfo("America/Halifax")


def is_scheduled_run(now: datetime) -> bool:
    """Return whether *now* is the 09:00 local run time on an XNYS session."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    local_now = now.astimezone(_HALIFAX)
    if local_now.weekday() >= 5 or (local_now.hour, local_now.minute) != (9, 0):
        return False

    calendar = xcals.get_calendar("XNYS")
    return calendar.is_session(pd.Timestamp(local_now.date()))
