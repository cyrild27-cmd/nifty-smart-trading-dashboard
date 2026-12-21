import pytest

import Paper_trading as paper


def make_long_trade():
    return paper.create_paper_trade(
        symbol="NIFTY 26000 CE",
        instrument_type="OPTION",
        side="LONG",
        entry_price=100,
        quantity=50,
        stop_loss=90,
        target_price=130,
        brokerage_per_order=20,
        slippage_per_unit=0.1,
        notes="paper test",
    )


def test_create_trade_is_simulation_record_with_valid_levels():
    trade = make_long_trade()
    assert trade["status"] == "OPEN"
    assert trade["side"] == "LONG"
    assert trade["quantity"] == 50
    assert trade["exit_time"] is None
    assert trade["trade_id"]


@pytest.mark.parametrize(
    "side,entry,stop,target",
    [
        ("LONG", 100, 90, 130),
        ("SHORT", 100, 110, 70),
    ],
)
def test_create_trade_accepts_valid_long_and_short_levels(side, entry, stop, target):
    trade = paper.create_paper_trade(
        "NIFTY OPTION", "OPTION", side, entry, 25, stop, target,
        brokerage_per_order=0,
    )
    assert trade["side"] == side


@pytest.mark.parametrize(
    "side,entry,stop,target",
    [
        ("LONG", 100, 100, 130),
        ("LONG", 100, 110, 130),
        ("SHORT", 100, 90, 70),
        ("SHORT", 100, 110, 120),
    ],
)
def test_create_trade_rejects_invalid_price_relationship(side, entry, stop, target):
    with pytest.raises(ValueError):
        paper.create_paper_trade(
            "NIFTY OPTION", "OPTION", side, entry, 25, stop, target
        )


@pytest.mark.parametrize("bad_value", [float("nan"), float("inf"), float("-inf")])
def test_create_trade_rejects_non_finite_prices_and_quantity(bad_value):
    with pytest.raises(ValueError):
        paper.create_paper_trade(
            "NIFTY OPTION", "OPTION", "LONG",
            bad_value, 25, 90, 130,
        )
    with pytest.raises(ValueError):
        paper.create_paper_trade(
            "NIFTY OPTION", "OPTION", "LONG",
            100, bad_value, 90, 130,
        )


def test_create_trade_rejects_fractional_quantity_and_negative_costs():
    with pytest.raises(ValueError, match="whole number"):
        paper.create_paper_trade("NIFTY OPTION", "OPTION", "LONG", 100, 1.5, 90, 130)
    with pytest.raises(ValueError, match="costs"):
        paper.create_paper_trade(
            "NIFTY OPTION", "OPTION", "LONG", 100, 25, 90, 130,
            brokerage_per_order=-1,
        )


def test_long_and_short_pnl_include_round_trip_costs():
    long = paper.calculate_paper_pnl(100, 120, 10, "LONG", 20, 0.5)
    short = paper.calculate_paper_pnl(100, 80, 10, "SHORT", 20, 0.5)
    assert long == {
        "gross_pnl": 200.0,
        "brokerage": 40.0,
        "slippage": 10.0,
        "net_pnl": 150.0,
    }
    assert short["gross_pnl"] == 200.0
    assert short["net_pnl"] == 150.0


def test_close_trade_returns_closed_copy_and_records_net_pnl():
    opened = make_long_trade()
    closed = paper.close_paper_trade(opened, 120, exit_reason="TARGET")
    assert opened["status"] == "OPEN"
    assert closed["status"] == "CLOSED"
    assert closed["exit_price"] == 120
    assert closed["exit_reason"] == "TARGET"
    assert closed["net_pnl"] == 960.0


def test_cannot_close_a_trade_twice():
    closed = paper.close_paper_trade(make_long_trade(), 120)
    with pytest.raises(ValueError, match="Only open"):
        paper.close_paper_trade(closed, 125)


@pytest.mark.parametrize(
    "price,expected",
    [
        (89, "STOP_LOSS_HIT"),
        (130, "TARGET_HIT"),
        (110, "HOLD"),
    ],
)
def test_long_trade_exit_triggers(price, expected):
    assert paper.check_trade_exit(make_long_trade(), price) == expected


def test_mark_to_market_does_not_close_trade():
    trade = make_long_trade()
    result = paper.mark_to_market(trade, 110)
    assert result["unrealized_gross_pnl"] == 500
    assert trade["status"] == "OPEN"


def test_summary_counts_closed_wins_losses_and_open_positions():
    winner = paper.close_paper_trade(make_long_trade(), 120, brokerage_per_order=0)
    loser = paper.close_paper_trade(make_long_trade(), 80, brokerage_per_order=0)
    summary = paper.calculate_paper_summary([winner, loser, make_long_trade()])
    assert summary["total_trades"] == 3
    assert summary["open_trades"] == 1
    assert summary["closed_trades"] == 2
    assert summary["winning_trades"] == 1
    assert summary["losing_trades"] == 1
    assert summary["win_rate"] == 50.0


def test_empty_summary_and_csv_export():
    assert paper.calculate_paper_summary([])["total_trades"] == 0
    assert paper.export_paper_trades([]) is None
    payload = paper.export_paper_trades([make_long_trade()])
    assert payload.startswith(b"trade_id,")



def test_performance_metrics_require_a_sample_and_report_expectancy():
    win = paper.close_paper_trade(
        paper.create_paper_trade("A", "OPTION", "LONG", 100, 10, 90, 130, brokerage_per_order=0),
        120, brokerage_per_order=0,
    )
    loss = paper.close_paper_trade(
        paper.create_paper_trade("B", "OPTION", "LONG", 100, 10, 90, 130, brokerage_per_order=0),
        80, brokerage_per_order=0,
    )
    result = paper.calculate_performance_metrics([win, loss])
    assert result["closed_trades"] == 2
    assert result["sample_status"] == "INSUFFICIENT SAMPLE"
    assert result["net_profit"] == 0
    assert result["expectancy_per_trade"] == 0
    assert result["profit_factor"] == 1.0
    assert result["max_closed_trade_drawdown"] == 200.0
    assert result["average_r_multiple"] == 0.0


def test_performance_metrics_exclude_open_trades_and_detect_sample_checkpoint():
    trades = []
    for i in range(30):
        opened = paper.create_paper_trade(
            f"OPT-{i}", "OPTION", "LONG", 100, 10, 90, 130,
            brokerage_per_order=0,
        )
        trades.append(paper.close_paper_trade(opened, 110, brokerage_per_order=0))
    trades.append(make_long_trade())
    result = paper.calculate_performance_metrics(trades)
    assert result["closed_trades"] == 30
    assert result["sample_status"] == "INITIAL SAMPLE REACHED — NOT VALIDATED"
    assert result["win_rate"] == 100.0
