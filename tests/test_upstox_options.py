from datetime import date, timedelta
import pytest

from upstox_options import fetch_option_contracts, fetch_option_chain, option_chain_frame


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def raise_for_status(self):
        return None
    def json(self):
        return self.payload


class FakeSession:
    def __init__(self, payload):
        self.payload = payload
        self.calls = []
    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return FakeResponse(self.payload)


def test_contracts_require_exact_underlying_and_verified_metadata():
    expiry = (date.today() + timedelta(days=7)).isoformat()
    payload = {"status": "success", "data": [
        {"underlying_key": "NSE_INDEX|Nifty 50", "instrument_type": "CE",
         "expiry": expiry, "strike_price": 25000, "lot_size": 75,
         "instrument_key": "NSE_FO|1"},
        {"underlying_key": "NSE_INDEX|Wrong", "instrument_type": "PE",
         "expiry": expiry, "strike_price": 25000, "lot_size": 75,
         "instrument_key": "NSE_FO|2"},
    ]}
    session = FakeSession(payload)
    rows = fetch_option_contracts("secret", "NSE_INDEX|Nifty 50", session=session)
    assert len(rows) == 1
    assert rows[0]["instrument_key"] == "NSE_FO|1"
    assert session.calls[0][1]["params"]["instrument_key"] == "NSE_INDEX|Nifty 50"


def test_contracts_fail_closed_when_no_valid_contracts():
    session = FakeSession({"status": "success", "data": []})
    with pytest.raises(RuntimeError):
        fetch_option_contracts("secret", "NSE_INDEX|Nifty 50", session=session)


def test_chain_requires_valid_broker_expiry_and_underlying():
    expiry = (date.today() + timedelta(days=7)).isoformat()
    payload = {"status": "success", "data": [
        {"expiry": expiry, "underlying_key": "NSE_INDEX|Nifty 50",
         "strike_price": 25000, "call_options": {"instrument_key": "NSE_FO|CE",
         "market_data": {"ltp": 100, "bid_price": 99, "ask_price": 101},
         "option_greeks": {"delta": 0.5}}, "put_options": {}},
        {"expiry": expiry, "underlying_key": "NSE_INDEX|Wrong", "strike_price": 25000},
    ]}
    session = FakeSession(payload)
    rows = fetch_option_chain("secret", "NSE_INDEX|Nifty 50", expiry, session=session)
    assert len(rows) == 1
    frame = option_chain_frame(rows)
    assert frame.iloc[0]["Strike"] == 25000
    assert frame.iloc[0]["CE Bid"] == 99


def test_invalid_expiry_is_rejected_before_request():
    session = FakeSession({"status": "success", "data": []})
    with pytest.raises(ValueError):
        fetch_option_chain("secret", "NSE_INDEX|Nifty 50", "next_week", session=session)
    assert not session.calls


def test_missing_token_or_underlying_is_rejected():
    with pytest.raises(ValueError):
        fetch_option_contracts("", "NSE_INDEX|Nifty 50")
    with pytest.raises(ValueError):
        fetch_option_contracts("secret", "")
