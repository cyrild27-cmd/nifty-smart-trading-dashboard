import pandas as pd
from futures_engine import analyse_futures_candles


def test_missing_volume_is_not_converted_to_zero_or_used_for_vwap():
    df = pd.DataFrame({
        "time": pd.date_range("2026-12-08 09:15", periods=2, freq="5min", tz="Asia/Kolkata"),
        "high": [101, 103], "low": [99, 101], "close": [100, 102],
        "volume": [1000, None], "oi": [50000, 50100],
    })
    result = analyse_futures_candles(df)
    assert result["volume"] is None
    assert result["vwap"] is None


def test_zero_volume_does_not_produce_vwap():
    df = pd.DataFrame({
        "time": pd.date_range("2026-12-08 09:15", periods=2, freq="5min", tz="Asia/Kolkata"),
        "high": [101, 103], "low": [99, 101], "close": [100, 102],
        "volume": [0, 0], "oi": [50000, 50100],
    })
    result = analyse_futures_candles(df)
    assert result["volume"] == 0.0
    assert result["vwap"] is None


def test_futures_price_and_oi_changes_are_returned_for_dashboard():
    df = pd.DataFrame({
        "time": pd.date_range("2026-12-08 09:15", periods=2, freq="5min", tz="Asia/Kolkata"),
        "high": [101, 104], "low": [99, 102], "close": [100, 103],
        "volume": [1000, 1200], "oi": [50000, 50500],
    })
    result = analyse_futures_candles(df)
    assert result["price_change"] == 3
    assert result["price_change_percent"] == 3
    assert result["oi_change"] == 500
    assert result["oi_change_percent"] == 1
    assert result["market_signal"] == "LONG BUILD-UP"
