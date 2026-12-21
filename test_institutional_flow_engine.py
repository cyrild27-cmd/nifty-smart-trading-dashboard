import pandas as pd
import institutional_flow_engine as flow


def test_records_convert_rupees_to_crore_and_preserve_segment():
    payload = {"data": {"NSE_FO|INDEX_FUTURES": [{
        "time_stamp": 1797379200000,
        "buy_amount": 25_000_000,
        "sell_amount": 10_000_000,
        "buy_contracts": 100,
        "sell_contracts": 40,
    }]}}
    rows = flow._records(payload, "FII")
    assert len(rows) == 1
    assert rows[0]["Investor"] == "FII"
    assert rows[0]["Segment"] == "NSE_FO|INDEX_FUTURES"
    assert rows[0]["Buy value (₹ crore)"] == 2.5
    assert rows[0]["Net flow (₹ crore)"] == 1.5


def test_fetch_combines_fii_and_dii_daily_data(monkeypatch):
    calls = []

    def fake_fetch(url, token, params):
        calls.append((url, params))
        if url.endswith("/fii"):
            return {"status": "success", "data": {"NSE_FO|INDEX_FUTURES": [{
                "time_stamp": 1797379200000, "buy_amount": 20_000_000,
                "sell_amount": 15_000_000,
            }]}}
        return {"status": "success", "data": {"NSE_EQ|CASH": [{
            "time_stamp": 1797379200000, "buy_amount": 30_000_000,
            "sell_amount": 25_000_000,
        }]}}

    monkeypatch.setattr(flow, "_fetch", fake_fetch)
    result = flow.fetch_institutional_flows("test-token", lookback_days=10)
    assert len(calls) == 2
    assert set(result["data"]["Investor"]) == {"FII", "DII"}
    assert set(result["data"]["Segment"]) == {"NSE_FO|INDEX_FUTURES", "NSE_EQ|CASH"}
    assert "not live intraday" in result["disclaimer"]


def test_missing_token_and_invalid_lookback_are_rejected():
    try:
        flow.fetch_institutional_flows("", 10)
        assert False, "missing token should be rejected"
    except ValueError:
        pass
    try:
        flow.fetch_institutional_flows("token", 31)
        assert False, "invalid lookback should be rejected"
    except ValueError:
        pass
