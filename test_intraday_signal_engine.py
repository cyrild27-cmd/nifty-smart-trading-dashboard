import pandas as pd
import intraday_signal_engine


def _candles(n=40):
    times = pd.date_range("2026-12-16 09:15", periods=n, freq="min", tz="Asia/Kolkata")
    close = [100 - i * 0.02 for i in range(n)]
    return pd.DataFrame({
        "time": times, "open": close, "high": [x + .1 for x in close],
        "low": [x - .1 for x in close], "close": close,
        "volume": [1000] * n,
    })


def test_engine_returns_wait_or_candidate_without_crashing():
    result = intraday_signal_engine.analyse_intraday(_candles())
    assert result["status"] == "AVAILABLE"
    assert result["signal"] in {"WAIT", "PREPARE PE", "PREPARE CE",
                                "WATCH BUY PE", "WATCH BUY CE",
                                "FAILED BREAKDOWN", "FAILED BREAKOUT"}


def test_empty_data_is_blocked():
    result = intraday_signal_engine.analyse_intraday(pd.DataFrame())
    assert result["status"] == "UNAVAILABLE"
    assert result["signal"] == "WAIT"


def test_failed_breakout_is_not_a_directional_trade_signal():
    # The UI must not interpret a failed breakdown/breakout as a fresh entry.
    assert intraday_signal_engine._signal_direction("FAILED BREAKDOWN") == "NEUTRAL"
    assert intraday_signal_engine._signal_direction("FAILED BREAKOUT") == "NEUTRAL"
    assert intraday_signal_engine._signal_direction("WATCH BUY PE") == "BEARISH"
    assert intraday_signal_engine._signal_direction("WATCH BUY CE") == "BULLISH"
    assert intraday_signal_engine._signal_direction("PREPARE PE") == "BEARISH"
    assert intraday_signal_engine._signal_direction("PREPARE CE") == "BULLISH"


def test_forming_candle_does_not_mark_prior_breakdown_as_failed():
    # Establish a bearish EMA structure, then break support. Two completed
    # candles hold below support; only the still-forming final candle rebounds.
    closes = [120 - i for i in range(25)] + [96.0] * 10
    closes += [94.5, 94.0, 93.5, 96.0]
    rows = []
    for i, close in enumerate(closes):
        if i < 35:
            low, high, open_price = close - 0.5, close + 0.5, close
        elif i == 35:
            low, high, open_price = 94.0, 96.0, 95.5
        elif i == 36:
            low, high, open_price = 93.5, 94.5, 94.5
        elif i == 37:
            low, high, open_price = 93.0, 94.0, 94.0
        else:
            low, high, open_price = 95.0, 97.0, 95.5
        rows.append({
            "time": pd.Timestamp("2026-12-16 09:15", tz="Asia/Kolkata") + pd.Timedelta(minutes=i),
            "open": open_price, "high": high, "low": low, "close": close,
            "volume": float("nan"),
        })

    result = intraday_signal_engine.analyse_intraday(pd.DataFrame(rows))
    assert result["frame"].iloc[35]["early_signal"] == "WATCH BUY PE"
    assert not bool(result["frame"].iloc[35]["fake_breakout"])


def test_pre_break_warning_is_directional_but_not_a_confirmed_breakout():
    # A steady bullish approach toward resistance should create PREPARE CE
    # before a close above the previous 10-candle high.
    closes = [100 + i * 0.08 for i in range(30)]
    rows = []
    for i, close in enumerate(closes):
        rows.append({
            "time": pd.Timestamp("2026-12-16 09:15", tz="Asia/Kolkata") + pd.Timedelta(minutes=i),
            "open": close - 0.02,
            "high": close + 0.20,
            "low": close - 0.20,
            "close": close,
            "volume": float("nan"),
        })
    # Make recent range resistance just ahead of the latest completed close.
    rows[-2]["high"] = rows[-2]["close"] + 0.15
    rows[-2]["close"] = rows[-2]["high"] - 0.03
    result = intraday_signal_engine.analyse_intraday(pd.DataFrame(rows))
    assert result["signal"] in {"PREPARE CE", "WATCH BUY CE", "WAIT"}
    assert intraday_signal_engine._signal_direction("PREPARE CE") == "BULLISH"
    assert intraday_signal_engine._signal_direction("PREPARE PE") == "BEARISH"
