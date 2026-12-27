import unittest
from datetime import datetime, timezone, timedelta
from paper_execution import validate_quote, open_long_option, mark_position, close_position

def quote(bid=99.0, ask=100.0, age=0):
    return {"bid": bid, "ask": ask, "bid_qty": 10, "ask_qty": 10,
            "timestamp": (datetime.now(timezone.utc)-timedelta(seconds=age)).isoformat()}

class PaperExecutionTests(unittest.TestCase):
    def test_rejects_stale_and_one_sided_quotes(self):
        self.assertFalse(validate_quote({"bid": 99, "ask": 100, "timestamp": quote()["timestamp"]}, 5)[0])
        q=quote(age=20)
        self.assertFalse(validate_quote(q, 5)[0])
        q.pop("ask")
        self.assertFalse(validate_quote(q)[0])

    def test_entry_uses_ask_and_checks_cash_and_risk(self):
        p,msg=open_long_option(instrument_key="NSE_FO|x", quote=quote(), quantity=20, lot_size=20,
          stop_loss=90, target=130, virtual_cash=5000, max_risk=300)
        self.assertIsNotNone(p)
        self.assertEqual(p.entry_price,100)
        self.assertIsNone(open_long_option(instrument_key="x",quote=quote(),quantity=20,lot_size=20,
          stop_loss=90,target=130,virtual_cash=1000,max_risk=300)[0])

    def test_exit_uses_bid_and_stop_loss(self):
        p,_=open_long_option(instrument_key="x",quote=quote(),quantity=20,lot_size=20,
          stop_loss=95,target=120,virtual_cash=5000,max_risk=200)
        p,msg=mark_position(p,quote(bid=94,ask=95))
        self.assertEqual(p.status,"CLOSED")
        self.assertEqual(p.exit_price,94)
        self.assertEqual(p.exit_reason,"STOP_LOSS")

    def test_manual_sell_closes_at_bid_and_records_net_pnl(self):
        p,_=open_long_option(instrument_key="x",quote=quote(),quantity=20,lot_size=20,
          stop_loss=90,target=130,virtual_cash=5000,max_risk=300)
        p,msg=close_position(p,quote(bid=105,ask=106),exit_slippage_per_unit=0.05,exit_charge_rate=0.001)
        self.assertEqual(p.status,"CLOSED")
        self.assertEqual(p.exit_reason,"MANUAL_SELL")
        self.assertAlmostEqual(p.exit_price,104.95)
        self.assertLess(p.net_pnl,p.gross_pnl)
        self.assertIn("no broker order",msg)

    def test_manual_sell_rejects_stale_quote(self):
        p,_=open_long_option(instrument_key="x",quote=quote(),quantity=20,lot_size=20,
          stop_loss=90,target=130,virtual_cash=5000,max_risk=300)
        p,msg=close_position(p,quote(age=20))
        self.assertEqual(p.status,"OPEN")
        self.assertIn("stale",msg.lower())

    def test_rejects_crossed_quote(self):
        self.assertFalse(validate_quote(quote(bid=101,ask=100))[0])


    def test_rejects_missing_or_zero_displayed_depth(self):
        q = quote()
        q.pop("bid_qty")
        self.assertFalse(validate_quote(q)[0])
        q = quote()
        q["ask_qty"] = 0
        self.assertFalse(validate_quote(q)[0])


    def test_risk_limit_includes_estimated_stop_exit_costs(self):
        position, message = open_long_option(
            instrument_key="x", quote=quote(), quantity=20, lot_size=20,
            stop_loss=90, target=130, virtual_cash=5000, max_risk=200.5,
            slippage_per_unit=0.0, entry_charge_rate=0.0,
            exit_slippage_per_unit=0.05, exit_charge_rate=0.0005,
        )
        self.assertIsNone(position)
        self.assertIn("maximum risk", message.lower())


    def test_target_exit_records_positive_net_pnl_after_costs(self):
        p, _ = open_long_option(
            instrument_key="x", quote=quote(), quantity=20, lot_size=20,
            stop_loss=90, target=120, virtual_cash=5000, max_risk=300,
        )
        p, message = mark_position(
            p, quote(bid=121, ask=122),
            exit_slippage_per_unit=0.05, exit_charge_rate=0.0005,
        )
        self.assertEqual(p.status, "CLOSED")
        self.assertEqual(p.exit_reason, "TARGET")
        self.assertAlmostEqual(p.exit_price, 120.95)
        self.assertGreater(p.net_pnl, 0)
        self.assertAlmostEqual(p.net_pnl, (120.95 - 100) * 20 - 120.95 * 20 * 0.0005)

    def test_stop_loss_exit_records_negative_net_pnl_after_costs(self):
        p, _ = open_long_option(
            instrument_key="x", quote=quote(), quantity=20, lot_size=20,
            stop_loss=95, target=120, virtual_cash=5000, max_risk=200,
        )
        p, message = mark_position(
            p, quote(bid=94, ask=95),
            exit_slippage_per_unit=0.05, exit_charge_rate=0.0005,
        )
        self.assertEqual(p.status, "CLOSED")
        self.assertEqual(p.exit_reason, "STOP_LOSS")
        self.assertAlmostEqual(p.exit_price, 93.95)
        self.assertLess(p.net_pnl, 0)
        self.assertAlmostEqual(p.net_pnl, (93.95 - 100) * 20 - 93.95 * 20 * 0.0005)


if __name__ == "__main__":
    unittest.main()
