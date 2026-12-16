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
    assert result["signal"] in {"WAIT", "WATCH BUY PE", "WATCH BUY CE",
                                "FAILED BREAKDOWN", "FAILED BREAKOUT"}


def test_empty_data_is_blocked():
    result = intraday_signal_engine.analyse_intraday(pd.DataFrame())
    assert result["status"] == "UNAVAILABLE"
    assert result["signal"] == "WAIT"
