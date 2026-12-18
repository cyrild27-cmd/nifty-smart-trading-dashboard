import math


def safe_float(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def _positive_integer(value, name, minimum=1):
    try:
        number = int(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be a whole number.")
    if isinstance(value, bool) or number != value or number < minimum:
        raise ValueError(f"{name} must be a whole number of at least {minimum}.")
    return number


def calculate_position_size(
    entry_price, stop_loss, max_risk, lot_size=1, side="LONG",
    slippage_per_unit=0, brokerage_per_order=20, number_of_orders=2,
    max_quantity=None
):
    """Cost-aware position sizing. Never returns a size above the risk budget."""
    entry = safe_float(entry_price)
    stop = safe_float(stop_loss)
    risk_limit = safe_float(max_risk)
    slippage = safe_float(slippage_per_unit)
    brokerage = safe_float(brokerage_per_order)

    if any(v is None for v in (entry, stop, risk_limit, slippage, brokerage)):
        raise ValueError("Please enter valid finite numerical values.")
    if entry <= 0 or stop <= 0:
        raise ValueError("Entry and stop-loss prices must be positive.")
    if risk_limit <= 0:
        raise ValueError("Risk limit must be positive.")
    if slippage < 0 or brokerage < 0:
        raise ValueError("Costs cannot be negative.")

    lot_value = safe_float(lot_size)
    if lot_value is None or lot_value <= 0 or not lot_value.is_integer():
        raise ValueError("Lot size must be a positive whole number.")
    lot = int(lot_value)
    orders = _positive_integer(number_of_orders, "Number of orders")

    side = str(side).strip().upper()
    if side == "LONG" and stop >= entry:
        raise ValueError("For LONG trades, stop loss must be below entry.")
    if side == "SHORT" and stop <= entry:
        raise ValueError("For SHORT trades, stop loss must be above entry.")
    if side not in ("LONG", "SHORT"):
        raise ValueError("Side must be LONG or SHORT.")

    risk_per_unit = abs(entry - stop) + (2.0 * slippage)
    fixed_cost = brokerage * orders
    available_for_market_risk = risk_limit - fixed_cost

    if available_for_market_risk <= 0:
        return {
            "quantity": 0, "lots": 0,
            "risk_per_unit": round(risk_per_unit, 2),
            "estimated_market_loss": 0.0,
            "estimated_costs": round(fixed_cost, 2),
            "estimated_loss": round(fixed_cost, 2),
            "risk_limit": round(risk_limit, 2),
            "risk_ok": False,
            "message": "Fixed estimated costs consume the risk budget; trade blocked."
        }

    quantity = (math.floor(available_for_market_risk / (risk_per_unit * lot)) * lot)

    if max_quantity is not None:
        maximum = safe_float(max_quantity)
        if maximum is None or maximum < 0:
            raise ValueError("Maximum quantity must be a non-negative finite number.")
        quantity = min(quantity, math.floor(maximum / lot) * lot)

    market_loss = risk_per_unit * quantity
    estimated_loss = market_loss + fixed_cost
    risk_ok = quantity > 0 and estimated_loss <= risk_limit + 1e-9

    return {
        "quantity": int(quantity),
        "lots": int(quantity // lot),
        "risk_per_unit": round(risk_per_unit, 2),
        "estimated_market_loss": round(market_loss, 2),
        "estimated_costs": round(fixed_cost, 2),
        "estimated_loss": round(estimated_loss, 2),
        "risk_limit": round(risk_limit, 2),
        "risk_ok": bool(risk_ok),
        "message": (
            "Cost-aware position size fits within the risk budget."
            if risk_ok else
            "Risk budget is too small for one complete lot after estimated costs."
        )
    }


def calculate_trade_risk(
    entry_price, stop_loss, target_price, quantity, side="LONG",
    brokerage_per_order=20, slippage_per_unit=0, number_of_orders=2
):
    entry, stop, target, qty = map(
        safe_float, (entry_price, stop_loss, target_price, quantity)
    )
    brokerage = safe_float(brokerage_per_order)
    slippage = safe_float(slippage_per_unit)

    if any(v is None for v in (entry, stop, target, qty, brokerage, slippage)):
        raise ValueError("Invalid trade inputs.")
    if min(entry, stop, target, qty) <= 0:
        raise ValueError("Prices and quantity must be positive.")
    if brokerage < 0 or slippage < 0:
        raise ValueError("Costs cannot be negative.")
    orders = _positive_integer(number_of_orders, "Number of orders")
    side = str(side).strip().upper()

    if side == "LONG":
        valid = stop < entry < target
    elif side == "SHORT":
        valid = target < entry < stop
    else:
        raise ValueError("Side must be LONG or SHORT.")
    if not valid:
        raise ValueError(f"{side} trade has an invalid stop/entry/target relationship.")

    gross_risk = abs(entry - stop) * qty
    gross_reward = abs(target - entry) * qty
    estimated_slippage = slippage * qty * 2
    estimated_brokerage = brokerage * orders
    estimated_loss = gross_risk + estimated_slippage + estimated_brokerage
    estimated_profit = gross_reward - estimated_slippage - estimated_brokerage
    reward_risk = estimated_profit / estimated_loss if estimated_loss > 0 else None

    return {
        "gross_risk": round(gross_risk, 2),
        "gross_reward": round(gross_reward, 2),
        "estimated_slippage": round(estimated_slippage, 2),
        "estimated_brokerage": round(estimated_brokerage, 2),
        "estimated_loss": round(estimated_loss, 2),
        "estimated_profit": round(estimated_profit, 2),
        "reward_risk": round(reward_risk, 2) if reward_risk is not None else None
    }


def validate_trade(
    estimated_loss, max_trade_risk, daily_loss, max_daily_loss,
    open_trade_risk=0
):
    loss, trade_limit, day_loss, day_limit, open_risk = map(
        safe_float,
        (estimated_loss, max_trade_risk, daily_loss, max_daily_loss, open_trade_risk)
    )
    if any(v is None for v in (loss, trade_limit, day_loss, day_limit, open_risk)):
        raise ValueError("Invalid risk validation inputs.")
    if min(loss, trade_limit, day_loss, day_limit, open_risk) < 0:
        raise ValueError("Risk values cannot be negative.")

    remaining = max(0.0, day_limit - day_loss - open_risk)
    checks = {
        "individual_risk_ok": loss <= trade_limit,
        "daily_risk_ok": loss <= remaining,
        "daily_limit_not_exceeded": day_loss + open_risk < day_limit
    }
    approved = all(checks.values())
    return {
        "approved": approved,
        "checks": checks,
        "remaining_daily_risk": round(remaining, 2),
        "message": "Risk checks passed." if approved else "Trade blocked by risk controls."
    }


def calculate_daily_risk(daily_loss, max_daily_loss, open_trade_risk=0):
    loss, limit, open_risk = map(
        safe_float, (daily_loss, max_daily_loss, open_trade_risk)
    )
    if any(v is None for v in (loss, limit, open_risk)):
        raise ValueError("Invalid daily risk values.")
    if min(loss, limit, open_risk) < 0:
        raise ValueError("Risk values cannot be negative.")
    total = loss + open_risk
    remaining = max(0.0, limit - total)
    return {
        "daily_limit": round(limit, 2),
        "realized_loss": round(loss, 2),
        "open_trade_risk": round(open_risk, 2),
        "total_risk_used": round(total, 2),
        "remaining_risk": round(remaining, 2),
        "used_percentage": round(total / limit * 100, 2) if limit > 0 else 100,
        "trading_allowed": limit > 0 and total < limit
    }


def calculate_stop_distance(entry_price, stop_loss):
    entry, stop = safe_float(entry_price), safe_float(stop_loss)
    if entry is None or stop is None or entry <= 0 or stop <= 0:
        raise ValueError("Invalid entry or stop-loss price.")
    distance = abs(entry - stop)
    return {"distance": round(distance, 2), "percentage": round(distance / entry * 100, 2)}
