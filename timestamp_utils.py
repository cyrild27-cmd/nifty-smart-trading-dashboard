"""Shared timestamp normalization for Indian market data.

Naive exchange timestamps are interpreted as Asia/Kolkata (IST).
Timezone-aware timestamps are converted to IST.
Invalid values remain NaT/None; they are never silently interpreted as UTC.
"""
from __future__ import annotations

from zoneinfo import ZoneInfo
import pandas as pd

IST = ZoneInfo("Asia/Kolkata")


def to_ist_timestamp(value):
    """Return a timezone-aware IST Timestamp, or NaT for invalid input."""
    try:
        # Upstox quote timestamps may be Unix seconds or milliseconds.
        if isinstance(value, (int, float)) or (
            isinstance(value, str) and value.strip().isdigit()
        ):
            numeric = int(value)
            if numeric >= 100_000_000_000:
                ts = pd.to_datetime(numeric, unit="ms", utc=True).tz_convert(IST)
            elif numeric >= 1_000_000_000:
                ts = pd.to_datetime(numeric, unit="s", utc=True).tz_convert(IST)
            else:
                return pd.NaT
        else:
            ts = pd.Timestamp(value)
        if pd.isna(ts):
            return pd.NaT
        if ts.tzinfo is None:
            return ts.tz_localize(IST)
        return ts.tz_convert(IST)
    except (TypeError, ValueError, OverflowError):
        return pd.NaT


def to_ist_series(values, index=None):
    """Normalize mixed naive/aware values safely to datetime64[ns, IST]."""
    if isinstance(values, pd.Series):
        source = values
        target_index = source.index if index is None else index
    else:
        source = pd.Series(values, index=index)
        target_index = source.index
    normalized = [to_ist_timestamp(value) for value in source.tolist()]
    return pd.Series(
        pd.to_datetime(normalized, errors="coerce"),
        index=target_index,
        name=getattr(source, "name", None),
    )


def format_ist_timestamp(value):
    """Format ISO timestamps or Unix epoch values as an explicit IST display."""
    if value is None or value == "":
        return "Unavailable"
    try:
        raw = str(value).strip()
        if raw.isdigit():
            numeric = int(raw)
            if numeric >= 100_000_000_000:
                ts = pd.to_datetime(numeric, unit="ms", utc=True).tz_convert(IST)
            elif numeric >= 1_000_000_000:
                ts = pd.to_datetime(numeric, unit="s", utc=True).tz_convert(IST)
            else:
                return "Unavailable"
        else:
            ts = pd.Timestamp(value)
            if pd.isna(ts):
                return "Unavailable"
            if ts.tzinfo is None:
                ts = ts.tz_localize(IST)
            else:
                ts = ts.tz_convert(IST)
        return ts.strftime("%Y-%m-%d %H:%M:%S IST")
    except (TypeError, ValueError, OverflowError):
        return "Unavailable"
