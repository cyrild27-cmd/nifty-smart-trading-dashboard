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
