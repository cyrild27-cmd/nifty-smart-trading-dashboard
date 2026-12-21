import pandas as pd
import pytest
import market_data


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(response=self)

    def json(self):
        return self._payload


def test_candle_parser_sorts_deduplicates_and_preserves_missing_volume():
    candles = [
        ["2026-12-08T09:20:00+05:30", 100, 105, 99, 104, None, None],
        ["2026-12-08T09:15:00+05:30", 98, 101, 97, 100, 0, 0],
        ["2026-12-08T09:20:00+05:30", 100, 106, 99, 105, None, None],
    ]
    df = market_data._candles_to_frame(candles)
    assert len(df) == 2
    assert df.iloc[-1]["close"] == 105
    assert pd.isna(df.iloc[-1]["volume"])
    assert str(df.iloc[0]["time"].tz) == "Asia/Kolkata"
    assert df.attrs["diagnostics"]["duplicate_timestamps_removed"] == 1


def test_candle_parser_rejects_invalid_ohlc():
    with pytest.raises(RuntimeError, match="failed OHLC validation"):
        market_data._candles_to_frame([
            ["2026-12-08T09:15:00+05:30", 100, 90, 95, 98, 10, 0]
        ])


def test_candle_fetch_calls_historical_and_intraday(monkeypatch):
    payload = {"status": "success", "data": {"candles": [
        ["2026-12-08T09:15:00+05:30", 100, 105, 99, 104, 1000, 0]
    ]}}
    calls = []
    def fake_get(url, headers, params=None, timeout=20):
        calls.append(url)
        return FakeResponse(payload)
    monkeypatch.setattr(market_data.requests, "get", fake_get)
    df = market_data.fetch_candle_data("safe-test-token", "NSE_INDEX|Nifty 50")
    assert len(calls) == 2
    assert len(df) == 1
    assert df.attrs["diagnostics"]["historical_rows_received"] == 1


def test_quote_snapshot_extracts_provider_fields(monkeypatch):
    payload = {"status": "success", "data": {"NSE_INDEX:Nifty 50": {
        "instrument_token": "NSE_INDEX|Nifty 50", "symbol": "NIFTY 50",
        "last_price": 25000.5, "volume": 0, "average_price": 0,
        "oi": 0, "timestamp": "2026-12-08T15:30:00+05:30",
        "last_trade_time": "1796724000000", "ohlc": {"close": 24990}
    }}}
    monkeypatch.setattr(market_data.requests, "get", lambda *a, **k: FakeResponse(payload))
    result = market_data.fetch_full_market_quote("safe-test-token", "NSE_INDEX|Nifty 50")
    assert result["last_price"] == 25000.5
    assert result["volume"] == 0
    assert result["source"] == "Upstox Full Market Quotes V3"


def test_missing_token_rejected_before_request():
    with pytest.raises(ValueError, match="access token is missing"):
        market_data.fetch_index_candles("", "NIFTY 50")
