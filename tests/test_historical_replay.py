import pandas as pd
import pytest
from historical_replay import replay_ema_supertrend

def test_replay_requires_validated_indicators():
    with pytest.raises(ValueError):
        replay_ema_supertrend(pd.DataFrame({"close":[1,2]}))

def test_replay_returns_explicit_model_risk_warning():
    n=6
    df=pd.DataFrame({
      "time":pd.date_range("2026-01-01",periods=n,freq="5min"),
      "open":[100,100,101,102,103,104],"high":[101,101,102,103,104,105],
      "low":[99,99,100,101,102,103],"close":[100,100,101,102,103,104],
      "ema9":[1,1,1,2,3,4],"ema20":[2,2,2,2,2,2],
      "supertrend_direction":[-1,-1,-1,1,1,1],"atr14":[1]*n})
    result=replay_ema_supertrend(df)
    assert "trades" in result
    assert "no bid/ask spread" in result["warning"]
