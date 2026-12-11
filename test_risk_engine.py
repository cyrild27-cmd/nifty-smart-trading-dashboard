import unittest
import risk_engine as r


class TestCostAwareSizing(unittest.TestCase):
    def test_brokerage_is_included_before_quantity(self):
        x = r.calculate_position_size(100, 90, 100, lot_size=1,
                                      brokerage_per_order=20, number_of_orders=2)
        self.assertEqual(x["quantity"], 6)
        self.assertLessEqual(x["estimated_loss"], 100)

    def test_whole_lot_rounding(self):
        x = r.calculate_position_size(100, 90, 250, lot_size=10,
                                      brokerage_per_order=0)
        self.assertEqual(x["quantity"] % 10, 0)
        self.assertLessEqual(x["estimated_loss"], 250)

    def test_fixed_costs_can_block_trade(self):
        x = r.calculate_position_size(100, 90, 30, brokerage_per_order=20)
        self.assertEqual(x["quantity"], 0)
        self.assertFalse(x["risk_ok"])

    def test_max_quantity_cap(self):
        x = r.calculate_position_size(100, 90, 1000, max_quantity=7,
                                      brokerage_per_order=0)
        self.assertLessEqual(x["quantity"], 7)

    def test_short_side(self):
        x = r.calculate_position_size(100, 110, 500, side="SHORT",
                                      brokerage_per_order=0)
        self.assertGreater(x["quantity"], 0)

    def test_wrong_stop_direction_rejected(self):
        with self.assertRaises(ValueError):
            r.calculate_position_size(100, 110, 500, side="LONG")

    def test_invalid_fractional_lot_rejected(self):
        with self.assertRaises(ValueError):
            r.calculate_position_size(100, 90, 500, lot_size=0.5)

    def test_nan_rejected(self):
        with self.assertRaises(ValueError):
            r.calculate_position_size(float("nan"), 90, 500)

    def test_trade_risk_long_and_short(self):
        long = r.calculate_trade_risk(100, 90, 120, 2, brokerage_per_order=0)
        short = r.calculate_trade_risk(100, 110, 80, 2, side="SHORT", brokerage_per_order=0)
        self.assertEqual(long["gross_risk"], 20)
        self.assertEqual(short["gross_reward"], 40)

    def test_daily_loss_blocks_at_limit(self):
        x = r.validate_trade(1, 100, 100, 100)
        self.assertFalse(x["approved"])


if __name__ == "__main__":
    unittest.main()
