from unittest.mock import Mock, patch
import futures_engine


def test_sensex_futures_search_uses_bse_and_exact_symbol():
    response = Mock()
    response.json.return_value = {
        "status": "success",
        "data": [{
            "instrument_type": "FUT",
            "underlying_symbol": "SENSEX",
            "expiry": "2027-01-28",
            "instrument_key": "BSE_FO|SENSEX_FUT"
        }]
    }
    response.raise_for_status.return_value = None
    with patch.object(futures_engine.requests, "get", return_value=response) as get:
        contract = futures_engine.find_nearest_futures_contract(
            "test-token", "SENSEX", underlying_symbol="SENSEX", exchange="BSE"
        )
    assert contract["instrument_key"] == "BSE_FO|SENSEX_FUT"
    params = get.call_args.kwargs["params"]
    assert params["exchanges"] == "BSE"
    assert params["query"] == "SENSEX"
    assert params["instrument_types"] == "FUT"


def test_unconfigured_futures_index_fails_closed():
    try:
        futures_engine.find_nearest_futures_contract("token", "UNSUPPORTED INDEX")
    except ValueError as exc:
        assert "mapping" in str(exc).lower()
    else:
        raise AssertionError("Unsupported futures mapping must fail closed.")
