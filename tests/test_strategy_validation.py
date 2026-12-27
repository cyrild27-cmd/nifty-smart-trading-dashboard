import pandas as pd

from strategy_validation import validate_index_strategy_out_of_sample


def frame(n=700):
    close = [20000 + i * 2 for i in range(n)]
    return pd.DataFrame({
        "time": pd.date_range("2026-01-01 09:15", periods=n, freq="5min"),
        "open": close, "high": [x + 5 for x in close], "low": [x - 5 for x in close],
        "close": close, "volume": [1000] * n, "ema9": [x + 2 for x in close],
        "ema20": [x + 1 for x in close], "ema50": [x for x in close],
        "vwap": [x - 1 for x in close], "rsi14": [60] * n, "atr14": [10] * n,
        "supertrend_direction": [1] * n,
    })


def test_walk_forward_validation_refuses_short_history():
    result = validate_index_strategy_out_of_sample(frame(100))
    assert result["status"] == "INSUFFICIENT DATA"
    assert result["approved"] is False


def test_walk_forward_validation_has_three_forward_windows_and_no_option_approval():
    result = validate_index_strategy_out_of_sample(frame())
    assert result["method"] == "EXPANDING WALK-FORWARD · 3 FORWARD WINDOWS"
    assert len(result["folds"]) == 3
    assert result["approved"] is False
    assert "not option execution" in result["validation_scope"].lower()
