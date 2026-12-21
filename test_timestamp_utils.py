import pandas as pd
from timestamp_utils import to_ist_timestamp, to_ist_series


def test_naive_timestamp_is_interpreted_as_ist():
    result = to_ist_timestamp("2026-12-09 09:15:00")
    assert str(result) == "2026-12-09 09:15:00+05:30"


def test_aware_utc_timestamp_is_converted_to_ist():
    result = to_ist_timestamp("2026-12-09T03:45:00Z")
    assert str(result) == "2026-12-09 09:15:00+05:30"


def test_mixed_naive_and_aware_series_normalizes_without_shifting_naive():
    result = to_ist_series(pd.Series([
        "2026-12-09 09:15:00",
        "2026-12-09T03:50:00Z",
        "not-a-time",
    ]))
    assert str(result.iloc[0]) == "2026-12-09 09:15:00+05:30"
    assert str(result.iloc[1]) == "2026-12-09 09:20:00+05:30"
    assert pd.isna(result.iloc[2])
    assert pd.api.types.is_datetime64_any_dtype(result.dtype)
    assert str(result.dt.tz) == "Asia/Kolkata"


def test_epoch_millisecond_quote_time_formats_as_ist():
    from timestamp_utils import format_ist_timestamp
    assert format_ist_timestamp("1797403566000") == "2026-12-16 12:16:06 IST"


def test_invalid_quote_time_is_unavailable():
    from timestamp_utils import format_ist_timestamp
    assert format_ist_timestamp("not-a-timestamp") == "Unavailable"


def test_to_ist_timestamp_accepts_epoch_seconds_and_milliseconds():
    assert str(to_ist_timestamp(1797403566)) == "2026-12-16 12:16:06+05:30"
    assert str(to_ist_timestamp("1797403566000")) == "2026-12-16 12:16:06+05:30"
