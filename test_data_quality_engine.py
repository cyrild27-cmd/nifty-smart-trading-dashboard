import pandas as pd
from data_quality_engine import check_data_quality


def sample_frame():
    times = pd.date_range("2026-12-04 09:15", periods=60, freq="5min", tz="Asia/Kolkata")
    return pd.DataFrame({
        "time": times, "open": 25000.0, "high": 25010.0,
        "low": 24990.0, "close": 25005.0,
        "volume": 0, "oi": 0,
    })


def test_index_does_not_fail_zero_volume_or_oi():
    report = check_data_quality(
        sample_frame(), instrument_type="index",
        now=pd.Timestamp("2026-12-06 12:00", tz="Asia/Kolkata"),
    )
    assert report["checks"]["volume_applicability"] == "not_required_for_index"
    assert report["checks"]["oi_applicability"] == "not_required_for_index"
    assert report["checks"]["unusual_time_gaps"] == 0


def test_futures_zero_fields_are_reported():
    report = check_data_quality(
        sample_frame(), instrument_type="futures",
        now=pd.Timestamp("2026-12-06 12:00", tz="Asia/Kolkata"),
    )
    assert report["checks"]["zero_volume_candles"] == 60
    assert report["checks"]["zero_oi_candles"] == 60


def test_closed_market_does_not_trigger_stale_warning():
    report = check_data_quality(
        sample_frame(), instrument_type="index",
        now=pd.Timestamp("2026-12-06 12:00", tz="Asia/Kolkata"),
    )
    assert report["checks"]["market_session_status"] == "CLOSED_OR_OUTSIDE_REGULAR_HOURS"
    assert not any("older than the freshness limit" in x for x in report["warnings"])


def test_open_market_old_data_is_flagged():
    report = check_data_quality(
        sample_frame(), instrument_type="index",
        now=pd.Timestamp("2026-12-04 15:25", tz="Asia/Kolkata"),
    )
    assert any("older than the freshness limit" in x for x in report["warnings"])
