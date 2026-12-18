import pandas as pd
import futures_engine


class FakeResponse:
    def raise_for_status(self):
        pass
    def json(self):
        return {"status": "success", "data": [
            {"instrument_type": "FUT", "underlying_symbol": "NIFTY",
             "expiry": 1798502399000, "instrument_key": "NSE_FO|NEAR", "trading_symbol": "NIFTY FUT NEAR"},
            {"instrument_type": "FUT", "underlying_symbol": "NIFTY",
             "expiry": 1801180799000, "instrument_key": "NSE_FO|FAR", "trading_symbol": "NIFTY FUT FAR"},
            {"instrument_type": "FUT", "underlying_symbol": "BANKNIFTY",
             "expiry": 1798502399000, "instrument_key": "NSE_FO|OTHER"},
        ]}


def test_nearest_future_handles_epoch_millisecond_expiry(monkeypatch):
    monkeypatch.setattr(futures_engine.requests, "get", lambda *a, **k: FakeResponse())
    result = futures_engine.find_nearest_futures_contract("local-test-token", "NIFTY 50")
    assert result["instrument_key"] == "NSE_FO|NEAR"
    assert result["expiry_date"] == pd.Timestamp(1798502399000, unit="ms", tz="UTC").date()
