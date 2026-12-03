import math


# =========================================
# RISK MANAGEMENT ENGINE
# =========================================

def safe_float(value):
    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


# =========================================
# 1. POSITION SIZING
# =========================================

def calculate_position_size(
    entry_price,
    stop_loss,
    max_risk,
    lot_size=1,
    side="LONG",
    slippage_per_unit=0,
    brokerage_per_order=20,
    number_of_orders=2,
    max_quantity=None
):
    """
    Calculates quantity based on maximum permitted risk.

    LONG:
        Stop loss must be below entry.

    SHORT:
        Stop loss must be above entry.

    Quantity is always rounded down to a complete lot.
    """

    entry = safe_float(entry_price)
    stop = safe_float(stop_loss)
    risk_limit = safe_float(max_risk)
    lot = safe_float(lot_size)
    slippage = safe_float(slippage_per_unit)
    brokerage = safe_float(brokerage_per_order)

    side = str(side).upper()

    if any(x is None for x in [
        entry, stop, risk_limit, lot,
        slippage, brokerage
    ]):
        raise ValueError("Please enter valid numerical values.")

    if entry <= 0 or stop <= 0:
        raise ValueError("Entry and stop-loss prices must be positive.")

    if risk_limit <= 0 or lot <= 0:
        raise ValueError("Risk limit and lot size must be positive.")

    if slippage < 0 or brokerage < 0:
        raise ValueError("Costs cannot be negative.")

    if number_of_orders < 1:
        raise ValueError("Number of orders must be at least one.")

    if side == "LONG" and stop >= entry:
        raise ValueError("For LONG trades, stop loss must be below entry.")

    if side == "SHORT" and stop <= entry:
        raise ValueError("For SHORT trades, stop loss must be above entry.")

    if side not in ["LONG", "SHORT"]:
        raise ValueError("Side must be LONG or SHORT.")

    price_risk = abs(entry - stop)

    # Estimated entry and exit slippage
    slippage_risk = slippage * 2

    risk_per_unit = price_risk + slippage_risk

    if risk_per_unit <= 0:
        raise ValueError("Risk per unit must be positive.")

    # Round quantity down to complete lots.
    estimated_lots = math.floor(
        risk_limit / (risk_per_unit * lot)
    )

    quantity = estimated_lots * int(lot)

    if max_quantity is not None:
        maximum = safe_float(max_quantity)

        if maximum is None or maximum < 0:
            raise ValueError("Maximum quantity is invalid.")

        maximum_lots = math.floor(maximum / lot)
        quantity = min(
            quantity,
            maximum_lots * int(lot)
        )

    if quantity <= 0:
        return {
            "quantity": 0,
            "lots": 0,
            "risk_per_unit": risk_per_unit,
            "estimated_loss": 0,
            "risk_limit": risk_limit,
            "message": "Risk limit is too small for one complete lot."
        }

    estimated_loss = (
        risk_per_unit * quantity
        + brokerage * number_of_orders
    )

    return {
        "quantity": int(quantity),
        "lots": int(quantity / lot),
        "risk_per_unit": round(risk_per_unit, 2),
        "estimated_loss": round(estimated_loss, 2),
        "risk_limit": risk_limit,
        "message": "Position size calculated."
    }


# =========================================
# 2. TRADE RISK AND REWARD
# =========================================

def calculate_trade_risk(
    entry_price,
    stop_loss,
    target_price,
    quantity,
    side="LONG",
    brokerage_per_order=20,
    slippage_per_unit=0,
    number_of_orders=2
):
    """
    Calculates estimated loss, reward and
    reward-to-risk ratio.

    This assumes the complete quantity is
    entered and exited at the specified prices.
    """

    entry = safe_float(entry_price)
    stop = safe_float(stop_loss)
    target = safe_float(target_price)
    qty = safe_float(quantity)
    brokerage = safe_float(brokerage_per_order)
    slippage = safe_float(slippage_per_unit)

    if any(x is None for x in [
        entry, stop, target, qty,
        brokerage, slippage
    ]):
        raise ValueError("Invalid trade inputs.")

    if min(entry, stop, target) <= 0:
        raise ValueError("Prices must be positive.")

    if qty <= 0:
        raise ValueError("Quantity must be positive.")

    if brokerage < 0 or slippage < 0:
        raise ValueError("Costs cannot be negative.")

    if number_of_orders < 1:
        raise ValueError("Number of orders must be at least one.")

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

    gross_risk = abs(entry - stop) * qty
    gross_reward = abs(target - entry) * qty

    estimated_slippage = slippage * qty * 2
    estimated_brokerage = brokerage * number_of_orders

    estimated_loss = (
        gross_risk
        + estimated_slippage
        + estimated_brokerage
    )

    estimated_profit = (
        gross_reward
        - estimated_slippage
        - estimated_brokerage
    )

    reward_risk = (
        estimated_profit / estimated_loss
        if estimated_loss > 0
        else None
    )

    return {
        "gross_risk": round(gross_risk, 2),
        "gross_reward": round(gross_reward, 2),
        "estimated_slippage": round(estimated_slippage, 2),
        "estimated_brokerage": round(estimated_brokerage, 2),
        "estimated_loss": round(estimated_loss, 2),
        "estimated_profit": round(estimated_profit, 2),
        "reward_risk": (
            round(reward_risk, 2)
            if reward_risk is not None
            else None
        )
    }


# =========================================
# 3. TRADE RISK VALIDATION
# =========================================

def validate_trade(
    estimated_loss,
    max_trade_risk,
    daily_loss,
    max_daily_loss,
    open_trade_risk=0
):
    """
    Checks whether a proposed trade fits
    within individual and daily risk limits.

    daily_loss should be a positive number
    representing the day's realized loss.
    """

    loss = safe_float(estimated_loss)
    trade_limit = safe_float(max_trade_risk)
    day_loss = safe_float(daily_loss)
    day_limit = safe_float(max_daily_loss)
    open_risk = safe_float(open_trade_risk)

    if any(x is None for x in [
        loss, trade_limit, day_loss,
        day_limit, open_risk
    ]):
        raise ValueError("Invalid risk validation inputs.")

    if min(loss, trade_limit, day_loss, day_limit, open_risk) < 0:
        raise ValueError("Risk values cannot be negative.")

    remaining_daily_risk = max(
        0,
        day_limit - day_loss - open_risk
    )

    checks = {
        "individual_risk_ok": loss <= trade_limit,
        "daily_risk_ok": loss <= remaining_daily_risk,
        "daily_limit_not_exceeded": day_loss + open_risk < day_limit
    }

    approved = all(checks.values())

    return {
        "approved": approved,
        "checks": checks,
        "remaining_daily_risk": round(
            remaining_daily_risk, 2
        ),
        "message": (
            "Risk checks passed."
            if approved
            else "Trade blocked by risk controls."
        )
    }


# =========================================
# 4. DAILY RISK SUMMARY
# =========================================

def calculate_daily_risk(
    daily_loss,
    max_daily_loss,
    open_trade_risk=0
):
    """
    Calculates remaining daily risk capacity.
    """

    loss = safe_float(daily_loss)
    limit = safe_float(max_daily_loss)
    open_risk = safe_float(open_trade_risk)

    if any(x is None for x in [
        loss, limit, open_risk
    ]):
        raise ValueError("Invalid daily risk values.")

    if min(loss, limit, open_risk) < 0:
        raise ValueError("Risk values cannot be negative.")

    total_exposure = loss + open_risk

    remaining = max(
        0,
        limit - total_exposure
    )

    used_percentage = (
        total_exposure / limit * 100
        if limit > 0
        else 100
    )

    return {
        "daily_limit": round(limit, 2),
        "realized_loss": round(loss, 2),
        "open_trade_risk": round(open_risk, 2),
        "total_risk_used": round(total_exposure, 2),
        "remaining_risk": round(remaining, 2),
        "used_percentage": round(used_percentage, 2),
        "trading_allowed": (
            limit > 0 and total_exposure < limit
        )
    }


# =========================================
# 5. STOP-LOSS DISTANCE
# =========================================

def calculate_stop_distance(
    entry_price,
    stop_loss
):
    entry = safe_float(entry_price)
    stop = safe_float(stop_loss)

    if entry is None or stop is None or entry <= 0:
        raise ValueError("Invalid entry or stop-loss price.")

    distance = abs(entry - stop)

    percentage = (
        distance / entry
    ) * 100

    return {
        "distance": round(distance, 2),
        "percentage": round(percentage, 2)
    }
