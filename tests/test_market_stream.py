from market_stream import extract_ltpc


def test_extract_ltpc_from_direct_payload():
    payload = {"ltpc": {"ltp": 25123.5, "ltt": 1760000000000}}
    assert extract_ltpc(payload)["ltp"] == 25123.5


def test_extract_ltpc_from_nested_full_feed_payload():
    payload = {
        "fullFeed": {
            "marketFF": {
                "ltpc": {"ltp": 25124.0, "ltt": 1760000001000}
            }
        }
    }
    assert extract_ltpc(payload)["ltp"] == 25124.0


def test_extract_ltpc_returns_empty_for_missing_tick():
    assert extract_ltpc({"marketFF": {"marketOHLC": {}}}) == {}


def test_extract_ltpc_handles_lists():
    payload = [{"ff": {"marketFF": {"ltpc": {"ltp": 25125.0}}}}]
    assert extract_ltpc(payload)["ltp"] == 25125.0

from market_stream import extract_best_quote


def test_extract_best_quote_from_upstox_bid_ask_depth():
    payload = {"fullFeed": {"marketFF": {"marketLevel": {"bidAskQuote": [
        {"bidP": 100.0, "askP": 100.5, "bidQ": 25, "askQ": 50}
    ]}}}}
    quote = extract_best_quote(payload, "2026-12-28T04:00:00+00:00")
    assert quote["bid"] == 100.0
    assert quote["ask"] == 100.5
    assert quote["bid_qty"] == 25
    assert quote["ask_qty"] == 50
    assert quote["timestamp"] == "2026-12-28T04:00:00+00:00"


def test_extract_best_quote_rejects_missing_or_one_sided_depth():
    assert extract_best_quote({"marketFF": {"marketLevel": {"bidAskQuote": []}}}) == {}
    assert extract_best_quote({"bidAskQuote": [{"bidP": 100.0}]}) == {}



def test_extract_server_timestamp_from_upstox_current_ts():
    from datetime import datetime, timezone
    from market_stream import extract_server_timestamp

    stamp = extract_server_timestamp({"currentTs": 1798430400000})
    assert stamp is not None
    parsed = datetime.fromisoformat(stamp)
    assert parsed.tzinfo == timezone.utc
    assert parsed.timestamp() == 1798430400


def test_extract_server_timestamp_fails_closed_for_missing_or_invalid_value():
    from market_stream import extract_server_timestamp

    assert extract_server_timestamp({}) is None
    assert extract_server_timestamp({"currentTs": "not-a-timestamp"}) is None
