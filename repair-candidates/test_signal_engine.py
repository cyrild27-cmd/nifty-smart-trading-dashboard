import importlib.util
from pathlib import Path
import unittest
import pandas as pd

# Load candidate engine under a private name.
# This prevents it from shadowing the production signal_engine.py.
_CANDIDATE_PATH = Path(__file__).with_name("signal_engine.py")
_SPEC = importlib.util.spec_from_file_location(
    "_repair_candidate_signal_engine", _CANDIDATE_PATH
)

if _SPEC is None or _SPEC.loader is None:
    raise ImportError("Unable to load repair-candidate signal_engine.py")

s = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(s)


class CombinedEngineTests(unittest.TestCase):
    def test_risk_defaults_to_false(self):
        x = s.generate_signal(pd.DataFrame(), now="2026-12-10T10:00:00+05:30")
        self.assertFalse(x["risk_ok"])
        self.assertEqual(x["status"], "NO TRADE")

    def test_missing_oi_does_not_become_zero_pcr(self):
        df = pd.DataFrame({"CE_OI":[100, None], "PE_OI":[50, 20]})
        x = s.evaluate_options({"data":df})
        self.assertFalse(x["available"])
        self.assertIsNone(x.get("aggregate_pcr"))

    def test_complete_oi_calculates_pcr(self):
        df = pd.DataFrame({"CE_OI":[100,100], "PE_OI":[80,80]})
        x = s.evaluate_options({"data":df})
        self.assertTrue(x["available"])
        self.assertAlmostEqual(x["aggregate_pcr"], .8)

    def test_small_futures_moves_are_neutral_not_directional(self):
        x = s.evaluate_futures({"price":100,"oi":1000,"price_change":.01,
                                "oi_change":1,"price_change_percent":.01,
                                "oi_change_percent":.01,"market_signal":"LONG BUILD-UP"})
        self.assertTrue(x["available"])
        self.assertEqual(x["score"],0)

    def test_future_timestamp_fails_freshness(self):
        df = pd.DataFrame({"time":["2026-12-10T10:10:00+05:30"]})
        ok,msg = s.check_data_freshness(df, now="2026-12-10T10:00:00+05:30")
        self.assertFalse(ok)
        self.assertIn("future",msg)

    def test_all_core_engines_required_even_if_two_available(self):
        df = pd.DataFrame([{"time":"2026-12-10T10:00:00+05:30","close":100,
                            "ema9":99,"ema20":98,"ema50":97,"ema200":95,
                            "rsi14":60,"macd":2,"macd_signal":1}])
        futures={"price":100,"oi":1000,"price_change":1,"oi_change":20,
                 "price_change_percent":.1,"oi_change_percent":.2}
        x=s.generate_signal(df,futures,None,risk_ok=True,now="2026-12-10T10:01:00+05:30")
        self.assertEqual(x["status"],"WAIT")
        self.assertFalse(x["all_core_engines_available"])


if __name__ == "__main__":
    unittest.main()
