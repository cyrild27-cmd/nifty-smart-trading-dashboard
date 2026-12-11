import numpy as np
import pandas as pd

from timestamp_utils import to_ist_series
from automated_validation_engine import validate_candles
from data_quality_engine import check_data_quality
from technical_analysis import calculate_indicators


def candles(times):
    n = len(times)
    return pd.DataFrame({
        "time": times,
        "open": np.arange(n, dtype=float) + 100,
        "high": np.arange(n, dtype=float) + 102,
        "low": np.arange(n, dtype=float) + 99,
        "close": np.arange(n, dtype=float) + 101,
        "volume": [10.0] * n,
        "oi": [1000.0] * n,
    })


def test_mixed_timestamps_are_normalized_to_ist():
    s = to_ist_series(pd.Series(["2026-12-09 09:15", "2026-12-09T03:50:00Z"]))
    assert str(s.iloc[0]) == "2026-12-09 09:15:00+05:30"
    assert str(s.iloc[1]) == "2026-12-09 09:20:00+05:30"


def test_validator_does_not_treat_naive_exchange_time_as_utc():
    d = candles(pd.date_range("2026-12-09 09:15", periods=3, freq="5min"))
    r = validate_candles(d, "index", now="2026-12-09 09:30+05:30")
    assert r["latest_time"].hour == 9
    assert r["latest_time"].minute == 25
    assert not any("future" in x.lower() for x in r["issues"])


def test_index_volume_and_oi_remain_optional():
    d = candles(pd.date_range("2026-12-09 09:15", periods=25, freq="5min")).drop(columns=["volume", "oi"])
    r = validate_candles(d, "index", now="2026-12-09 11:20+05:30")
    assert r["status"] != "RED"


def test_futures_negative_volume_and_oi_are_rejected_by_quality_check():
    d = candles(pd.date_range("2026-12-09 09:15", periods=25, freq="5min"))
    d.loc[0, "volume"] = -1
    d.loc[1, "oi"] = -1
    r = check_data_quality(d, instrument_type="futures", now="2026-12-09 11:20+05:30")
    assert any("negative" in issue.lower() for issue in r["issues"])


def test_vwap_is_withheld_when_session_volume_is_incomplete():
    d = candles(pd.date_range("2026-12-09 09:15", periods=30, freq="5min"))
    d.loc[5, "volume"] = np.nan
    result = calculate_indicators(d)
    assert result["vwap"].isna().all()


def test_vwap_is_withheld_when_session_volume_is_all_zero():
    d = candles(pd.date_range("2026-12-09 09:15", periods=30, freq="5min"))
    d["volume"] = 0
    result = calculate_indicators(d)
    assert result["vwap"].isna().all()
