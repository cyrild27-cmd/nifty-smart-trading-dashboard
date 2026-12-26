import unittest
from market_universe import INDEX_UNIVERSE, get_instrument_key, resolve_from_instrument_master, derivative_eligibility

class MarketUniverseTests(unittest.TestCase):
    def test_existing_verified_keys_are_preserved(self):
        by_code = {item.code: item for item in INDEX_UNIVERSE}
        self.assertEqual(by_code["NIFTY50"].instrument_key, "NSE_INDEX|Nifty 50")
        self.assertEqual(by_code["BANKNIFTY"].instrument_key, "NSE_INDEX|Nifty Bank")

    def test_sensex_key_is_not_guessed(self):
        sensex = next(item for item in INDEX_UNIVERSE if item.code == "SENSEX")
        self.assertIsNone(get_instrument_key(sensex))

    def test_resolves_exact_exchange_and_alias(self):
        sensex = next(item for item in INDEX_UNIVERSE if item.code == "SENSEX")
        rows = [{"exchange": "BSE", "segment": "INDEX", "name": "SENSEX", "instrument_key": "BSE_INDEX|verified-sensex"}]
        self.assertEqual(resolve_from_instrument_master(rows, sensex), "BSE_INDEX|verified-sensex")

    def test_ambiguous_match_fails_closed(self):
        sensex = next(item for item in INDEX_UNIVERSE if item.code == "SENSEX")
        rows = [
            {"exchange": "BSE", "segment": "INDEX", "name": "SENSEX", "instrument_key": "A"},
            {"exchange": "BSE", "segment": "INDEX", "name": "BSE SENSEX", "instrument_key": "B"},
        ]
        self.assertIsNone(resolve_from_instrument_master(rows, sensex))

    def test_derivatives_need_verified_contracts(self):
        sensex = next(item for item in INDEX_UNIVERSE if item.code == "SENSEX")
        self.assertFalse(derivative_eligibility(sensex)[0])
        self.assertFalse(derivative_eligibility(sensex, [])[0])
        rows = [{"instrument_key": "BSE_FO|x", "expiry": "2027-01-01", "lot_size": 20}]
        self.assertTrue(derivative_eligibility(sensex, rows)[0])

if __name__ == "__main__":
    unittest.main()
