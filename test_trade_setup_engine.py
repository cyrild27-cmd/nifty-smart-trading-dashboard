import pandas as pd

import trade_setup_engine


def _chain():
    return pd.DataFrame([{
        "strike": 25000, "spot": 25020,
        "CE_Instrument_Key": "CE-25000", "PE_Instrument_Key": "PE-25000",
        "CE_Bid": 99, "CE_Ask": 100, "CE_LTP": 99.5,
        "PE_Bid": 105, "PE_Ask": 106, "PE_LTP": 105.5,
        "expiry": "2026-12-24",
    }, {
        "strike": 25100, "spot": 25020,
        "CE_Instrument_Key": "CE-25100", "PE_Instrument_Key": "PE-25100",
        "CE_Bid": 80, "CE_Ask": 81, "CE_LTP": 80.5,
        "PE_Bid": 120, "PE_Ask": 121, "PE_LTP": 120.5,
        "expiry": "2026-12-24",
    }])


def test_bullish_selects_call_and_long_position():
    result = trade_setup_engine.build_option_setup(_chain(), "BULLISH", 65, 7500)
    assert result["available"] is True
    assert result["option_type"] == "CE"
    assert result["position_side"] == "LONG"
    assert result["entry"] == 100
    assert result["stop_loss"] < result["entry"] < result["target"]
    assert result["quantity"] % 65 == 0


def test_bearish_selects_put_but_still_long_option():
    result = trade_setup_engine.build_option_setup(_chain(), "BEARISH", 65, 7500)
    assert result["available"] is True
    assert result["option_type"] == "PE"
    assert result["position_side"] == "LONG"


def test_neutral_direction_does_not_force_contract():
    result = trade_setup_engine.build_option_setup(_chain(), "NEUTRAL", 65, 7500)
    assert result["available"] is False


def test_missing_bid_ask_blocks_setup():
    frame = _chain()
    frame["CE_Ask"] = None
    result = trade_setup_engine.build_option_setup(frame, "BULLISH", 65, 7500)
    assert result["available"] is False


def test_wide_spread_blocks_setup():
    frame = _chain()
    frame.loc[0, "CE_Bid"] = 80
    frame.loc[0, "CE_Ask"] = 100
    frame.loc[1, "CE_Bid"] = 60
    frame.loc[1, "CE_Ask"] = 81
    result = trade_setup_engine.build_option_setup(frame, "BULLISH", 65, 7500)
    assert result["available"] is False
