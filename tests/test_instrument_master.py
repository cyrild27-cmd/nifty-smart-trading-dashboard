import unittest
from instrument_master import resolve_index, resolve_option_contract

class InstrumentMasterTests(unittest.TestCase):
    def test_exact_exchange_index_match(self):
        rows=[
          {"exchange":"BSE","segment":"BSE_INDEX","instrument_type":"INDEX","name":"SENSEX","instrument_key":"BSE_INDEX|SENSEX"},
          {"exchange":"NSE","segment":"NSE_INDEX","instrument_type":"INDEX","name":"SENSEX","instrument_key":"NSE_INDEX|wrong"}
        ]
        got=resolve_index(rows,exchange="BSE",aliases=("SENSEX","BSE SENSEX"))
        self.assertEqual(got["instrument_key"],"BSE_INDEX|SENSEX")

    def test_ambiguous_index_fails_closed(self):
        rows=[{"exchange":"NSE","segment":"NSE_INDEX","instrument_type":"INDEX","name":"NIFTY 50","instrument_key":f"NSE_INDEX|{i}"} for i in (1,2)]
        self.assertIsNone(resolve_index(rows,exchange="NSE",aliases=("NIFTY 50",)))

    def test_option_requires_exact_underlying_expiry_strike_and_type(self):
        rows=[{"underlying_key":"BSE_INDEX|SENSEX","expiry":"2026-12-31","strike_price":82000,
               "instrument_type":"CE","instrument_key":"BSE_FO|1","lot_size":20}]
        self.assertEqual(resolve_option_contract(rows,underlying_key="BSE_INDEX|SENSEX",expiry="2026-12-31",strike=82000,option_type="CE")["lot_size"],20)
        self.assertIsNone(resolve_option_contract(rows,underlying_key="NSE_INDEX|NIFTY",expiry="2026-12-31",strike=82000,option_type="CE"))

if __name__ == "__main__":
    unittest.main()
