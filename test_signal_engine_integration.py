import pandas as pd
from signal_engine import evaluate_futures, evaluate_options, generate_signal


def test_futures_engine_direct_result_is_recognised():
    result = {"market_signal": "LONG BUILD-UP", "price_change": 10, "oi_change": 100}
    checked = evaluate_futures(result)
    assert checked["available"] is True
    assert checked["score"] == 2


def test_options_dataframe_pcr_is_recognised():
    result = {"data": pd.DataFrame({"CE OI": [100, 100], "PE OI": [150, 150]})}
    checked = evaluate_options(result)
    assert checked["available"] is True
    assert checked["aggregate_pcr"] == 1.5


def test_all_three_engines_are_counted_when_available():
    df = pd.DataFrame([{
        "time": pd.Timestamp.now(tz="Asia/Kolkata"), "close": 25000,
        "ema9": 24990, "ema20": 24980, "ema50": 24970, "ema200": 24900,
        "rsi14": 55, "macd": 5, "macd_signal": 2,
        "vwap": 24990, "supertrend": 24980
    }])
    futures = {"market_signal": "LONG BUILD-UP", "price_change": 10, "oi_change": 100}
    options = {"intelligence": {"aggregate_pcr": 1.25}}
    result = generate_signal(df, futures, options, risk_ok=True)
    assert result["available_engines"] == 3
    assert result["futures"]["available"] is True
    assert result["options"]["available"] is True
