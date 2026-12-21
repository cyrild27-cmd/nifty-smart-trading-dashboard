import pandas as pd
from signal_engine import (
    evaluate_futures,
    evaluate_options,
    evaluate_technical,
    generate_signal,
    safe_float,
)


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
def test_empty_technical_data_is_rejected():
    result = evaluate_technical(pd.DataFrame())

    assert result["available"] is False
    assert result["score"] == 0


def test_only_one_evidence_group_is_insufficient():
    df = pd.DataFrame([{
        "close": 25000,
        "ema9": 24990,
        "ema20": 24980,
        "ema50": 24970,
    }])

    result = evaluate_technical(df)

    assert result["available"] is False
    assert result["evidence_groups"] == ["trend"]


def test_two_independent_evidence_groups_are_accepted():
    df = pd.DataFrame([{
        "close": 25000,
        "ema9": 24990,
        "ema20": 24980,
        "ema50": 24970,
        "rsi14": 60,
    }])

    result = evaluate_technical(df)

    assert result["available"] is True
    assert "trend" in result["evidence_groups"]
    assert "momentum" in result["evidence_groups"]


def test_missing_indicators_cannot_create_false_signal():
    df = pd.DataFrame([{
        "close": 25000,
        "ema9": None,
        "ema20": None,
        "ema50": None,
        "ema200": None,
        "rsi14": None,
        "macd": None,
        "macd_signal": None,
        "vwap": None,
        "supertrend": None,
    }])

    result = evaluate_technical(df)

    assert result["available"] is False
    assert result["score"] == 0
    assert result["evidence_groups"] == []


def test_safe_float_rejects_infinity():
    assert safe_float(float("inf")) is None
    assert safe_float(float("-inf")) is None
    assert safe_float(float("nan")) is None
