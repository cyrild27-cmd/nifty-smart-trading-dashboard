import pandas as pd
from strategy_validation import validate_index_strategy_out_of_sample


def test_holdout_validation_refuses_short_history():
    frame = pd.DataFrame({"time":pd.date_range("2026-01-01", periods=100, freq="5min"),
      "open":[100]*100,"high":[101]*100,"low":[99]*100,"close":[100]*100,
      "ema9":[100]*100,"ema20":[100]*100,"supertrend_direction":[1]*100,"atr14":[1]*100})
    result = validate_index_strategy_out_of_sample(frame)
    assert result["status"] == "INSUFFICIENT DATA"
    assert result["approved"] is False


def test_holdout_validation_does_not_claim_option_approval():
    frame = pd.DataFrame({"time":pd.date_range("2026-01-01", periods=350, freq="5min"),
      "open":[100]*350,"high":[101]*350,"low":[99]*350,"close":[100]*350,
      "ema9":[100]*350,"ema20":[100]*350,"supertrend_direction":[1]*350,"atr14":[1]*350})
    result = validate_index_strategy_out_of_sample(frame)
    assert result["status"] == "INSUFFICIENT TRADES"
    assert result["approved"] is False
    assert "not option execution" in result["validation_scope"].lower()
