import pandas as pd
from unittest.mock import patch
import multi_index_intelligence as pipeline


def candles():
    return pd.DataFrame({
        "time": pd.date_range("2026-12-28 09:15", periods=5, freq="5min", tz="Asia/Kolkata"),
        "open":[100]*5,"high":[102]*5,"low":[99]*5,"close":[101]*5,"volume":[100]*5,
    })


def test_runs_index_context_independently_and_keeps_risk_blocked():
    report={"decision":"WAIT","direction":"NEUTRAL","paper_trade_eligible":False,
            "practice_only_eligible":False,"explanation":"risk gate blocked","engines":{},"warnings":[]}
    with patch.object(pipeline,"fetch_market_news",return_value=[]), \
         patch.object(pipeline,"fetch_candle_data",return_value=candles()), \
         patch.object(pipeline,"detect_market_regime",return_value={"analysis":{"direction":"NEUTRAL"}}), \
         patch.object(pipeline,"analyse_multi_timeframe",return_value={"combined":{"overall_signal":"SIDEWAYS"}}), \
         patch.object(pipeline,"check_data_quality",return_value={"status":"GOOD"}), \
         patch.object(pipeline,"validate_candles",return_value={"status":"GREEN"}), \
         patch.object(pipeline,"fetch_futures_analysis",return_value={"analysis":{}}), \
         patch.object(pipeline,"fetch_option_contracts",return_value=[{"_expiry_date":"2026-12-31"}]), \
         patch.object(pipeline,"fetch_option_chain",return_value=[{"strike_price":100,"call_options":{},"put_options":{}}]), \
         patch.object(pipeline,"analyse_option_chain",return_value=pd.DataFrame({"strike":[100]})), \
         patch.object(pipeline,"calculate_option_intelligence",return_value={"aggregate_pcr":None}), \
         patch.object(pipeline,"build_combined_intelligence",return_value=report) as combine:
        results=pipeline.run_multi_index_analysis("token",{"NIFTY50":"NSE_INDEX|Nifty 50","SENSEX":"BSE_INDEX|SENSEX","FINNIFTY":"NSE_INDEX|Nifty Fin Service","MIDCPNIFTY":"NSE_INDEX|Nifty Midcap Select"})
    assert set(results)=={"NIFTY50","SENSEX","FINNIFTY","MIDCPNIFTY"}
    assert combine.call_count==4
    assert all(x["paper_trade_eligible"] is False for x in results.values())
    assert all(x["decision"]=="WAIT" for x in results.values())


def test_missing_index_candles_fail_closed():
    with patch.object(pipeline,"fetch_market_news",return_value=[]), \
         patch.object(pipeline,"fetch_candle_data",side_effect=RuntimeError("API unavailable")):
        result=pipeline.run_multi_index_analysis("token",{"NIFTY50":"NSE_INDEX|Nifty 50"})
    assert result["NIFTY50"]["decision"]=="WAIT"
    assert result["NIFTY50"]["paper_trade_eligible"] is False
