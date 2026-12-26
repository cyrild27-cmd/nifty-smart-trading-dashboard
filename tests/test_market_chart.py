from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import pytest

from market_chart import _decode, add_technical_indicators, fetch_upstox_candles
from market_chart_view import build_market_chart


def candles(n=260):
    times = pd.date_range("2026-01-01", periods=n, freq="5min", tz="Asia/Kolkata")
    close = [100 + i * 0.1 + (i % 7) * 0.05 for i in range(n)]
    return pd.DataFrame({
        "time": times, "open": [v-0.05 for v in close],
        "high": [v+0.2 for v in close], "low": [v-0.2 for v in close],
        "close": close, "volume": [1000+i for i in range(n)], "oi": [None]*n,
    })


class Response:
    status_code = 200
    def __init__(self, payload):
        self.payload = payload
    def json(self):
        return self.payload
    def raise_for_status(self):
        return None


class Session:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []
    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return Response(self.payload)


def test_decode_validates_ohlc_and_timezone():
    payload = {"status":"success","data":{"candles":[
        ["2026-01-01T09:15:00+05:30",100,102,99,101,1000,50],
        ["2026-01-01T09:20:00+05:30",100,99,101,98,1000,50],
    ]}}
    frame = _decode(payload)
    assert len(frame) == 1
    assert str(frame.iloc[0]["time"].tz) == "Asia/Kolkata"


def test_indicator_columns_are_calculated():
    frame = add_technical_indicators(candles())
    for column in ("ema9","ema20","ema50","ema200","rsi14","macd",
                   "macd_signal","macd_hist","atr14","vwap","supertrend"):
        assert column in frame
    assert pd.notna(frame.iloc[-1]["ema200"])
    assert pd.notna(frame.iloc[-1]["supertrend"])
    assert frame.iloc[-1]["supertrend_direction"] in (-1, 1)
    assert 0 <= frame.iloc[-1]["rsi14"] <= 100


def test_chart_renderer_returns_interactive_plotly_figure():
    frame = add_technical_indicators(candles())
    fig = build_market_chart(frame, "NIFTY 50 · 5m")
    assert len(fig.data) >= 6
    assert fig.layout.height == 850


def test_fetch_uses_upstox_intraday_and_historical_v3():
    payload = {"status":"success","data":{"candles":[
        ["2026-01-01T09:15:00+05:30",100,102,99,101,1000,50]
    ]}}
    session = Session(payload)
    now = datetime(2026,1,1,10,0,tzinfo=ZoneInfo("Asia/Kolkata"))
    frame, source = fetch_upstox_candles(
        "token","NSE_INDEX|Nifty 50","5",session=session,now=now
    )
    assert len(frame) == 1
    assert len(session.calls) == 2
    assert "/intraday/" in session.calls[0][0]
    assert "/minutes/5/" in session.calls[1][0]
    assert "Upstox" not in source
