import pandas as pd
from veteran_strategies import evaluate_veteran_strategies


def sample_frame(n=80):
    close = [100 + i * 0.1 for i in range(n)]
    return pd.DataFrame({
        "time": pd.date_range("2026-12-01 09:15", periods=n, freq="5min"),
        "open": close, "high": [x + 1 for x in close],
        "low": [x - 1 for x in close], "close": close,
        "volume": [1000] * n, "ema9": close, "ema20": [x - .2 for x in close],
        "ema50": [x - .5 for x in close], "vwap": [x - .1 for x in close],
        "rsi14": [60] * n, "atr14": [1] * n,
        "supertrend_direction": [1] * n,
    })


def test_strategy_evaluation_requires_minimum_history():
    result = evaluate_veteran_strategies(sample_frame(40))
    assert result["status"] == "INSUFFICIENT DATA"
    assert result["strategies"] == []


def test_strategy_results_use_closed_candle_and_never_approve_trading():
    frame = sample_frame()
    result = evaluate_veteran_strategies(frame)
    assert result["status"] == "RESEARCH ONLY"
    assert result["candle_time"] == str(frame.iloc[-2]["time"])
    assert all(x["signal"] in {"CANDIDATE", "WAIT"} for x in result["strategies"])
    assert "do not approve" in result["message"].lower()


def test_missing_volume_is_not_assumed_to_be_confirmed():
    frame = sample_frame()
    frame["volume"] = None
    result = evaluate_veteran_strategies(frame)
    assert result["volume_ratio"] is None
    assert all(x["score"] <= 4 for x in result["strategies"])
