import pandas as pd

from automated_validation_engine import run_dashboard_audit, validate_candles


NOW = "2026-12-09 13:30+05:30"


def candles():
    return pd.DataFrame({
        "time": pd.date_range("2026-12-09 13:10", periods=3, freq="5min", tz="Asia/Kolkata"),
        "open": [100, 101, 102],
        "high": [102, 103, 104],
        "low": [99, 100, 101],
        "close": [101, 102, 103],
    })


def test_unselected_index_missing_is_amber_not_red():
    report = run_dashboard_audit(
        {"NIFTY 50": candles(), "BANK NIFTY": None},
        {},
        now=NOW,
        selected_index="NIFTY 50",
    )
    assert report["reports"]["BANK NIFTY index"]["status"] == "AMBER"
    assert report["overall_status"] != "RED"


def test_selected_index_missing_is_red():
    report = run_dashboard_audit(
        {"NIFTY 50": None, "BANK NIFTY": None},
        {},
        now=NOW,
        selected_index="NIFTY 50",
    )
    assert report["reports"]["NIFTY 50 index"]["status"] == "RED"
    assert report["reports"]["BANK NIFTY index"]["status"] == "AMBER"
    assert report["overall_status"] == "RED"


def test_invalid_selected_index_ohlc_remains_red():
    data = candles()
    data.loc[1, "high"] = 90
    report = run_dashboard_audit(
        {"NIFTY 50": data, "BANK NIFTY": None},
        {},
        now=NOW,
        selected_index="NIFTY 50",
    )
    assert report["reports"]["NIFTY 50 index"]["status"] == "RED"
    assert report["overall_status"] == "RED"

def test_cash_index_volume_vwap_note_is_informational_not_amber():
    report = validate_candles(candles(), "index", now=NOW)
    assert report["status"] == "GREEN"
    assert not report["warnings"]
    assert any("volume and VWAP are optional" in item for item in report["checks"])
