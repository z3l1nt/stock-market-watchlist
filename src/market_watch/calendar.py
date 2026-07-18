from datetime import datetime

import exchange_calendars as xcals
import pandas as pd


def is_scheduled_run(now: datetime) -> bool:
    """Return whether *now* is the 09:00 local run time on an XNYS session."""
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    if now.weekday() >= 5 or (now.hour, now.minute, now.second, now.microsecond) != (9, 0, 0, 0):
        return False

    calendar = xcals.get_calendar("XNYS")
    return calendar.is_session(pd.Timestamp(now.date()))
