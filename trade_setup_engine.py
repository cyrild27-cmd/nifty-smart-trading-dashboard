"""Conservative, explainable option-premium setup proposals for paper review only."""
from __future__ import annotations

import math
import pandas as pd

import risk_engine


def build_option_setup(option_chain, market_direction, lot_size, max_risk,
                       brokerage_per_order=20, slippage_per_unit=0, max_quantity=None,
                       stop_fraction=0.25, reward_multiple=3.5):
    """Select nearest-ATM CE/PE and derive LONG-option levels from verified quotes.

    Entry uses the displayed ask (conservative buy-side assumption). Stop and
    target are proposed premium-based levels, not a validated prediction.
    """
    direction = str(market_direction or "").upper().strip()
    if direction not in {"BULLISH", "BEARISH"}:
        return {"available": False, "message": "No clear market direction; no option setup proposed."}
    if not isinstance(option_chain, pd.DataFrame) or option_chain.empty:
        return {"available": False, "message": "Fresh option-chain data is unavailable."}
    try:
        lot = int(lot_size)
        budget = float(max_risk)
    except (TypeError, ValueError, OverflowError):
        return {"available": False, "message": "Verified lot size or risk budget is invalid."}
    if lot <= 0 or budget <= 0:
        return {"available": False, "message": "A positive verified lot size and risk budget are required."}

    option_type = "CE" if direction == "BULLISH" else "PE"
    key_col, bid_col, ask_col, ltp_col = (
        f"{option_type}_Instrument_Key", f"{option_type}_Bid",
        f"{option_type}_Ask", f"{option_type}_LTP"
    )
    required = {"strike", "spot", key_col, bid_col, ask_col, ltp_col}
    if not required.issubset(option_chain.columns):
        return {"available": False, "message": "Option chain is missing contract or bid/ask quote fields."}

    frame = option_chain.copy()
    for col in ("strike", "spot", bid_col, ask_col, ltp_col):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.dropna(subset=["strike", "spot", bid_col, ask_col, ltp_col])
    frame = frame[
        (frame["strike"] > 0) & (frame["spot"] > 0)
        & (frame[bid_col] > 0) & (frame[ask_col] > 0)
        & (frame[ask_col] >= frame[bid_col])
        & frame[key_col].notna()
    ].copy()
    if frame.empty:
        return {"available": False, "message": "No contract has a valid instrument key and positive two-sided bid/ask quote."}

    frame["atm_distance"] = (frame["strike"] - frame["spot"]).abs()
    frame["spread_fraction"] = (frame[ask_col] - frame[bid_col]) / ((frame[ask_col] + frame[bid_col]) / 2)
    frame = frame[frame["spread_fraction"] <= 0.10]
    if frame.empty:
        return {"available": False, "message": "Available option spreads exceed the 10% quote-quality limit."}
    row = frame.sort_values(["atm_distance", "spread_fraction"]).iloc[0]

    entry = float(row[ask_col])
    stop = round(entry * (1.0 - float(stop_fraction)), 2)
    target = round(entry + (entry - stop) * float(reward_multiple), 2)
    if not (0 < stop < entry < target):
        return {"available": False, "message": "Calculated option premium levels are invalid."}

    sizing = risk_engine.calculate_position_size(
        entry_price=entry, stop_loss=stop, max_risk=budget,
        lot_size=lot, side="LONG", max_quantity=max_quantity,
        slippage_per_unit=slippage_per_unit,
        brokerage_per_order=brokerage_per_order,
    )
    qty = int(sizing.get("quantity", 0))
    if not sizing.get("risk_ok") or qty < lot:
        return {"available": False, "message": sizing.get("message", "Risk sizing did not approve one complete lot."), "risk": sizing}

    rr = risk_engine.calculate_trade_risk(
        entry_price=entry, stop_loss=stop, target_price=target,
        quantity=qty, side="LONG",
        brokerage_per_order=brokerage_per_order,
        slippage_per_unit=slippage_per_unit, number_of_orders=2,
    )
    if rr.get("reward_risk") is None or rr["reward_risk"] < 3.0:
        return {"available": False, "message": "Cost-adjusted reward/risk is below 3:1; setup blocked.", "risk": sizing, "reward_risk": rr}

    return {
        "available": True,
        "market_direction": direction,
        "option_type": option_type,
        "position_side": "LONG",
        "strike": float(row["strike"]),
        "expiry": str(row.get("expiry", "")),
        "instrument_key": str(row[key_col]).strip(),
        "bid": float(row[bid_col]),
        "ask": entry,
        "ltp": float(row[ltp_col]),
        "spread_percent": round(float(row["spread_fraction"]) * 100, 2),
        "entry": entry,
        "stop_loss": stop,
        "target": target,
        "stop_rule": f"{(1.0-float(stop_fraction))*100:.0f}% premium stop",
        "target_rule": f"{float(reward_multiple):.1f}R gross target; cost-adjusted minimum 3:1",
        "quantity": qty,
        "lot_size": lot,
        "lots": int(qty // lot),
        "risk": sizing,
        "reward_risk": rr,
        "message": "Proposed levels use the current ask, a 25% premium stop and a 3.5R gross target. This rule is a paper-test hypothesis, not a validated strategy.",
    }
