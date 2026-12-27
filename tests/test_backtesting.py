import pandas as pd
from backtesting import backtest_veteran_strategy, compare_veteran_strategies


def frame(n=140):
    close = [20000 + i * 2 for i in range(n)]
    return pd.DataFrame({
        "time": pd.date_range("2026-01-01 09:15", periods=n, freq="5min"),
        "open": close, "high": [x + 5 for x in close], "low": [x - 5 for x in close],
        "close": close, "volume": [1000] * n, "ema9": [x + 2 for x in close],
        "ema20": [x + 1 for x in close], "ema50": [x for x in close],
        "vwap": [x - 1 for x in close], "rsi14": [60] * n, "atr14": [10] * n,
        "supertrend_direction": [1] * n,
    })


def test_backtest_rejects_unknown_strategy_and_invalid_costs():
    data = frame()
    try:
        backtest_veteran_strategy(data, "not-a-strategy")
        assert False
    except ValueError:
        pass
    try:
        backtest_veteran_strategy(data, "trend_pullback", fee_bps=-1)
        assert False
    except ValueError:
        pass


def test_backtest_has_explicit_costs_and_no_option_claim():
    result = backtest_veteran_strategy(frame(), "trend_pullback")
    assert result["status"] in {"RESEARCH COMPLETE", "NO QUALIFYING TRADES"}
    assert "no options premium" in result["message"].lower()
    assert result["settings"]["fee_bps_per_side"] == 3.0


def test_compare_returns_all_seven_candidates():
    result = compare_veteran_strategies(frame())
    assert len(result) == 7
    assert {x["strategy_id"] for x in result} == {
        "trend_pullback", "vwap_reclaim", "opening_range_breakout",
        "range_breakout_retest", "vwap_rejection",
        "opening_range_breakdown", "range_breakdown_retest",
    }



def test_bar_exit_checks_stop_before_target_for_same_candle():
    import pandas as pd
    from backtesting import _bar_exit

    position = {"side": "LONG", "stop": 95.0, "target": 115.0}
    bar = pd.Series({"open": 100.0, "low": 94.0, "high": 116.0})
    assert _bar_exit(position, bar) == (95.0, "STOP_LOSS")

    short_position = {"side": "SHORT", "stop": 105.0, "target": 85.0}
    short_bar = pd.Series({"open": 100.0, "low": 84.0, "high": 106.0})
    assert _bar_exit(short_position, short_bar) == (105.0, "STOP_LOSS")


def test_bar_exit_models_adverse_stop_gap_at_open():
    import pandas as pd
    from backtesting import _bar_exit

    long_position = {"side": "LONG", "stop": 95.0, "target": 115.0}
    long_gap = pd.Series({"open": 90.0, "low": 89.0, "high": 100.0})
    assert _bar_exit(long_position, long_gap) == (90.0, "STOP_LOSS")

    short_position = {"side": "SHORT", "stop": 105.0, "target": 85.0}
    short_gap = pd.Series({"open": 110.0, "low": 100.0, "high": 111.0})
    assert _bar_exit(short_position, short_gap) == (110.0, "STOP_LOSS")
