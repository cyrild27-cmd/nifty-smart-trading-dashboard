import math
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd


IST = ZoneInfo("Asia/Kolkata")


# =========================================
# PAPER TRADING ENGINE
# =========================================

def current_time():
    return datetime.now(IST)


def safe_float(value):
    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


# =========================================
# 1. CREATE A PAPER TRADE
# =========================================

def create_paper_trade(
    symbol,
    instrument_type,
    side,
    entry_price,
    quantity,
    stop_loss,
    target_price,
    brokerage_per_order=20,
    slippage_per_unit=0,
    notes=""
):
    """
    Creates a simulated trade.

    LONG = Buy and later sell.
    SHORT = Sell and later buy back.

    No real orders are placed.
    """

    entry = safe_float(entry_price)
    qty = safe_float(quantity)
    stop = safe_float(stop_loss)
    target = safe_float(target_price)
    brokerage = safe_float(brokerage_per_order)
    slippage = safe_float(slippage_per_unit)

    if any(x is None for x in [
        entry, qty, stop, target,
        brokerage, slippage
    ]):
        raise ValueError("Please enter valid trade values.")

    if not symbol:
        raise ValueError("Trade symbol is required.")

    if entry <= 0 or qty <= 0:
        raise ValueError("Entry price and quantity must be positive.")

    if min(stop, target) <= 0:
        raise ValueError("Stop-loss and target must be positive.")

    if brokerage < 0 or slippage < 0:
        raise ValueError("Trading costs cannot be negative.")

    if qty != int(qty):
        raise ValueError("Quantity must be a whole number.")

    side = str(side).upper()

    if side == "LONG":

        if not stop < entry < target:
            raise ValueError(
                "LONG trade requires stop < entry < target."
            )

    elif side == "SHORT":

        if not target < entry < stop:
            raise ValueError(
                "SHORT trade requires target < entry < stop."
            )

    else:
        raise ValueError("Side must be LONG or SHORT.")

    trade = {
        "trade_id": str(uuid.uuid4())[:8].upper(),
        "symbol": str(symbol).upper(),
        "instrument_type": str(instrument_type).upper(),
        "side": side,
        "entry_time": current_time(),
        "entry_price": entry,
        "quantity": int(qty),
        "stop_loss": stop,
        "target_price": target,
        "exit_time": None,
        "exit_price": None,
        "status": "OPEN",
        "gross_pnl": 0.0,
        "brokerage": 0.0,
        "slippage": 0.0,
        "net_pnl": 0.0,
        "notes": str(notes)
    }

    return trade


# =========================================
# 2. CALCULATE TRADE P&L
# =========================================

def calculate_paper_pnl(
    entry_price,
    exit_price,
    quantity,
    side="LONG",
    brokerage_per_order=20,
    slippage_per_unit=0
):

    entry = safe_float(entry_price)
    exit_value = safe_float(exit_price)
    qty = safe_float(quantity)
    brokerage = safe_float(brokerage_per_order)
    slippage = safe_float(slippage_per_unit)

    if any(x is None for x in [
        entry, exit_value, qty,
        brokerage, slippage
    ]):
        raise ValueError("Invalid P&L inputs.")

    if min(entry, exit_value, qty) <= 0:
        raise ValueError("Prices and quantity must be positive.")

    if brokerage < 0 or slippage < 0:
        raise ValueError("Costs cannot be negative.")

    if qty != int(qty):
        raise ValueError("Quantity must be a whole number.")

    side = str(side).upper()

    if side == "LONG":
        gross_pnl = (exit_value - entry) * qty

    elif side == "SHORT":
        gross_pnl = (entry - exit_value) * qty

    else:
        raise ValueError("Side must be LONG or SHORT.")

    estimated_slippage = slippage * qty * 2
    estimated_brokerage = brokerage * 2

    net_pnl = (
        gross_pnl
        - estimated_slippage
        - estimated_brokerage
    )

    return {
        "gross_pnl": round(gross_pnl, 2),
        "brokerage": round(estimated_brokerage, 2),
        "slippage": round(estimated_slippage, 2),
        "net_pnl": round(net_pnl, 2)
    }


# =========================================
# 3. CLOSE A PAPER TRADE
# =========================================

def close_paper_trade(
    trade,
    exit_price,
    brokerage_per_order=20,
    slippage_per_unit=0,
    exit_reason="MANUAL"
):
    """
    Closes an open simulated trade.
    Returns a new trade dictionary.
    """

    if not isinstance(trade, dict):
        raise ValueError("Invalid trade record.")

    if trade.get("status") != "OPEN":
        raise ValueError("Only open trades can be closed.")

    exit_value = safe_float(exit_price)

    if exit_value is None or exit_value <= 0:
        raise ValueError("Invalid exit price.")

    result = dict(trade)

    pnl = calculate_paper_pnl(
        entry_price=result["entry_price"],
        exit_price=exit_value,
        quantity=result["quantity"],
        side=result["side"],
        brokerage_per_order=brokerage_per_order,
        slippage_per_unit=slippage_per_unit
    )

    result["exit_time"] = current_time()
    result["exit_price"] = exit_value
    result["status"] = "CLOSED"
    result["gross_pnl"] = pnl["gross_pnl"]
    result["brokerage"] = pnl["brokerage"]
    result["slippage"] = pnl["slippage"]
    result["net_pnl"] = pnl["net_pnl"]
    result["exit_reason"] = str(exit_reason).upper()

    return result


# =========================================
# 4. UPDATE OPEN TRADE MARKET VALUE
# =========================================

def mark_to_market(
    trade,
    current_price,
    brokerage_per_order=20,
    slippage_per_unit=0
):
    """
    Calculates estimated unrealized P&L
    without closing the trade.
    """

    if not isinstance(trade, dict):
        raise ValueError("Invalid trade record.")

    if trade.get("status") != "OPEN":
        raise ValueError("Trade is not open.")

    price = safe_float(current_price)

    if price is None or price <= 0:
        raise ValueError("Invalid current market price.")

    pnl = calculate_paper_pnl(
        entry_price=trade["entry_price"],
        exit_price=price,
        quantity=trade["quantity"],
        side=trade["side"],
        brokerage_per_order=brokerage_per_order,
        slippage_per_unit=slippage_per_unit
    )

    return {
        "trade_id": trade["trade_id"],
        "current_price": price,
        "unrealized_gross_pnl": pnl["gross_pnl"],
        "estimated_costs": (
            pnl["brokerage"] + pnl["slippage"]
        ),
        "unrealized_net_pnl": pnl["net_pnl"]
    }


# =========================================
# 5. CHECK STOP-LOSS AND TARGET
# =========================================

def check_trade_exit(trade, current_price):

    if not isinstance(trade, dict):
        raise ValueError("Invalid trade record.")

    if trade.get("status") != "OPEN":
        return "NOT_OPEN"

    price = safe_float(current_price)

    if price is None or price <= 0:
        raise ValueError("Invalid current price.")

    side = trade["side"]
    stop = float(trade["stop_loss"])
    target = float(trade["target_price"])

    if side == "LONG":

        if price <= stop:
            return "STOP_LOSS_HIT"

        if price >= target:
            return "TARGET_HIT"

    elif side == "SHORT":

        if price >= stop:
            return "STOP_LOSS_HIT"

        if price <= target:
            return "TARGET_HIT"

    return "HOLD"


# =========================================
# 6. PAPER TRADING SUMMARY
# =========================================

def calculate_paper_summary(trades):

    if trades is None:
        trades = []

    df = pd.DataFrame(trades)

    if df.empty:
        return {
            "total_trades": 0,
            "open_trades": 0,
            "closed_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "win_rate": 0.0,
            "gross_pnl": 0.0,
            "net_pnl": 0.0,
            "average_profit": 0.0,
            "average_loss": 0.0
        }

    if "status" not in df.columns:
        raise ValueError("Trade status column is missing.")

    closed = df[df["status"] == "CLOSED"].copy()

    open_trades = df[df["status"] == "OPEN"]

    if not closed.empty:
        closed["net_pnl"] = pd.to_numeric(
            closed["net_pnl"],
            errors="coerce"
        ).fillna(0)

        closed["gross_pnl"] = pd.to_numeric(
            closed["gross_pnl"],
            errors="coerce"
        ).fillna(0)

    wins = closed[closed["net_pnl"] > 0]
    losses = closed[closed["net_pnl"] < 0]

    total_closed = len(closed)

    win_rate = (
        len(wins) / total_closed * 100
        if total_closed > 0
        else 0
    )

    return {
        "total_trades": len(df),
        "open_trades": len(open_trades),
        "closed_trades": total_closed,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "win_rate": round(win_rate, 2),
        "gross_pnl": round(
            closed["gross_pnl"].sum(), 2
        ) if total_closed else 0.0,
        "net_pnl": round(
            closed["net_pnl"].sum(), 2
        ) if total_closed else 0.0,
        "average_profit": round(
            wins["net_pnl"].mean(), 2
        ) if not wins.empty else 0.0,
        "average_loss": round(
            losses["net_pnl"].mean(), 2
        ) if not losses.empty else 0.0
    }


# =========================================
# 7. CONVERT TRADES TO DATAFRAME
# =========================================

def trades_to_dataframe(trades):

    if not trades:
        return pd.DataFrame()

    return pd.DataFrame(trades)


# =========================================
# 8. EXPORT PAPER TRADING JOURNAL
# =========================================

def export_paper_trades(trades):

    df = trades_to_dataframe(trades)

    if df.empty:
        return None

    return df.to_csv(index=False).encode("utf-8")



# =========================================
# 9. CLOSED-TRADE PERFORMANCE / SAMPLE QUALITY
# =========================================

def calculate_performance_metrics(trades, minimum_sample=30, stronger_sample=100):
    """Summarise closed outcomes; sample thresholds are research checkpoints, not proof of edge."""
    records = [
        trade for trade in (trades or [])
        if isinstance(trade, dict) and str(trade.get("status", "")).upper() == "CLOSED"
    ]
    # Journal retrieval is newest-first; performance/drawdown must be chronological.
    records.sort(
        key=lambda trade: str(
            trade.get("exit_time") or trade.get("entry_time") or ""
        )
    )
    outcomes = []
    for trade in records:
        try:
            pnl = float(trade.get("net_pnl", 0) or 0)
            entry = float(trade.get("entry_price", 0) or 0)
            stop = float(trade.get("stop_loss", 0) or 0)
            qty = int(trade.get("quantity", 0) or 0)
            risk = abs(entry - stop) * qty
            if math.isfinite(pnl):
                outcomes.append({"pnl": pnl, "risk": risk if risk > 0 else None})
        except (TypeError, ValueError, OverflowError):
            continue

    count = len(outcomes)
    wins = [row["pnl"] for row in outcomes if row["pnl"] > 0]
    losses = [row["pnl"] for row in outcomes if row["pnl"] < 0]
    net_values = [row["pnl"] for row in outcomes]
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    expectancy = sum(net_values) / count if count else 0.0

    equity_curve = 0.0
    peak = 0.0
    max_drawdown = 0.0
    for value in net_values:
        equity_curve += value
        peak = max(peak, equity_curve)
        max_drawdown = max(max_drawdown, peak - equity_curve)

    r_values = [
        row["pnl"] / row["risk"]
        for row in outcomes if row["risk"] and row["risk"] > 0
    ]
    if count >= stronger_sample:
        sample_status = "LARGER SAMPLE — REVIEW REQUIRED"
    elif count >= minimum_sample:
        sample_status = "INITIAL SAMPLE REACHED — NOT VALIDATED"
    else:
        sample_status = "INSUFFICIENT SAMPLE"

    return {
        "closed_trades": count,
        "minimum_sample": int(minimum_sample),
        "stronger_sample": int(stronger_sample),
        "sample_status": sample_status,
        "win_rate": round(len(wins) / count * 100, 2) if count else 0.0,
        "net_profit": round(sum(net_values), 2),
        "expectancy_per_trade": round(expectancy, 2),
        "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss > 0 else (None if gross_profit > 0 else 0.0),
        "gross_profit": round(gross_profit, 2),
        "gross_loss": round(gross_loss, 2),
        "max_closed_trade_drawdown": round(max_drawdown, 2),
        "average_r_multiple": round(sum(r_values) / len(r_values), 3) if r_values else None,
        "positive_trades": len(wins),
        "negative_trades": len(losses),
        "breakeven_trades": count - len(wins) - len(losses),
    }
