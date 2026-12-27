"""Conservative long-option paper execution using executable bid/ask quotes."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from math import ceil, floor, isfinite
from typing import Any
import uuid

@dataclass
class PaperPosition:
    trade_id: str
    instrument_key: str
    side: str
    quantity: int
    entry_price: float
    stop_loss: float
    target: float
    entry_time: str
    status: str = "OPEN"
    exit_price: float | None = None
    exit_time: str | None = None
    gross_pnl: float = 0.0
    charges: float = 0.0
    net_pnl: float = 0.0
    exit_reason: str | None = None

def _num(value: Any) -> float | None:
    try:
        n = float(value)
        return n if isfinite(n) else None
    except (TypeError, ValueError):
        return None

def validate_quote(quote: dict, max_age_seconds: float = 5.0, now: datetime | None = None) -> tuple[bool, str]:
    bid, ask = _num(quote.get("bid")), _num(quote.get("ask"))
    if bid is None or ask is None or bid <= 0 or ask <= 0:
        return False, "A positive two-sided bid/ask quote is required."
    if bid > ask:
        return False, "Crossed market quote rejected."
    bid_qty, ask_qty = _num(quote.get("bid_qty")), _num(quote.get("ask_qty"))
    if bid_qty is None or ask_qty is None:
        return False, "Both best-bid and best-ask quantities are required."
    if bid_qty <= 0 or ask_qty <= 0:
        return False, "Displayed best-level quantities must be positive."
    stamp = quote.get("timestamp")
    if not stamp:
        return False, "Quote timestamp is missing."
    try:
        ts = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        if ts.tzinfo is None:
            return False, "Quote timestamp must include a timezone."
        age = ((now or datetime.now(timezone.utc)) - ts.astimezone(timezone.utc)).total_seconds()
    except (TypeError, ValueError):
        return False, "Quote timestamp is invalid."
    if age < -2 or age > max_age_seconds:
        return False, f"Quote is stale or from the future ({age:.1f}s)."
    return True, "Quote valid."

def open_long_option(*, instrument_key: str, quote: dict, quantity: int, lot_size: int,
                     stop_loss: float, target: float, virtual_cash: float,
                     max_risk: float, slippage_per_unit: float = 0.0,
                     entry_charge_rate: float = 0.0, exit_slippage_per_unit: float = 0.0,
                     exit_charge_rate: float = 0.0, max_quote_age_seconds: float = 5.0) -> tuple[PaperPosition | None, str]:
    ok, reason = validate_quote(quote, max_quote_age_seconds)
    if not ok:
        return None, reason
    if not instrument_key or quantity <= 0 or lot_size <= 0 or quantity % lot_size:
        return None, "Instrument, positive quantity and valid lot-size multiple are required."
    bid, ask = float(quote["bid"]), float(quote["ask"])
    entry = ask + max(0.0, float(slippage_per_unit))
    sl, tgt = _num(stop_loss), _num(target)
    cash, risk = _num(virtual_cash), _num(max_risk)
    if sl is None or tgt is None or sl <= 0 or tgt <= entry or sl >= entry:
        return None, "For a long option, require 0 < stop-loss < executable entry < target."
    if cash is None or risk is None or cash <= 0 or risk <= 0:
        return None, "Virtual cash and maximum risk must be positive."
    capital_required = entry * quantity
    risk_amount = (entry - sl) * quantity
    entry_charges = capital_required * max(0.0, float(entry_charge_rate))
    estimated_stop_exit = max(0.0, sl - max(0.0, float(exit_slippage_per_unit)))
    estimated_exit_charges = estimated_stop_exit * quantity * max(0.0, float(exit_charge_rate))
    estimated_worst_case_loss = (
        risk_amount + max(0.0, float(exit_slippage_per_unit)) * quantity
        + entry_charges + estimated_exit_charges
    )
    if capital_required + entry_charges > cash:
        return None, "Insufficient virtual cash including estimated entry charges."
    if estimated_worst_case_loss > risk:
        return None, "Trade exceeds the configured maximum risk after estimated entry/stop-exit costs."
    pos = PaperPosition(str(uuid.uuid4()), instrument_key, "BUY", quantity, entry, sl, tgt,
                        datetime.now(timezone.utc).isoformat(), charges=entry_charges)
    return pos, "Paper position opened at simulated ask plus configured slippage."

def mark_position(position: PaperPosition, quote: dict, *, exit_slippage_per_unit: float = 0.0,
                  exit_charge_rate: float = 0.0, max_quote_age_seconds: float = 5.0) -> tuple[PaperPosition, str]:
    if position.status != "OPEN":
        return position, "Position is already closed."
    ok, reason = validate_quote(quote, max_quote_age_seconds)
    if not ok:
        return position, "EXIT NOT EXECUTED: " + reason
    bid = float(quote["bid"])
    reason = None
    if bid <= position.stop_loss:
        reason = "STOP_LOSS"
    elif bid >= position.target:
        reason = "TARGET"
    if reason is None:
        return position, "Position remains open; no exit level reached."
    exit_price = max(0.0, bid - max(0.0, float(exit_slippage_per_unit)))
    gross = (exit_price - position.entry_price) * position.quantity
    exit_charges = exit_price * position.quantity * max(0.0, float(exit_charge_rate))
    position.exit_price = exit_price
    position.exit_time = datetime.now(timezone.utc).isoformat()
    position.gross_pnl = gross
    position.charges += exit_charges
    position.net_pnl = gross - position.charges
    position.status = "CLOSED"
    position.exit_reason = reason
    return position, f"Position closed by {reason} using simulated bid."

def position_to_dict(position: PaperPosition) -> dict:
    return asdict(position)


def close_position(position: PaperPosition, quote: dict, *,
                   exit_slippage_per_unit: float = 0.0,
                   exit_charge_rate: float = 0.0,
                   max_quote_age_seconds: float = 5.0) -> tuple[PaperPosition, str]:
    """Manually sell/close an open long option at the executable bid."""
    if position.status != "OPEN":
        return position, "Position is already closed."
    ok, reason = validate_quote(quote, max_quote_age_seconds)
    if not ok:
        return position, "SELL NOT EXECUTED: " + reason
    bid = float(quote["bid"])
    exit_price = max(0.0, bid - max(0.0, float(exit_slippage_per_unit)))
    gross = (exit_price - position.entry_price) * position.quantity
    exit_charges = exit_price * position.quantity * max(0.0, float(exit_charge_rate))
    position.exit_price = exit_price
    position.exit_time = datetime.now(timezone.utc).isoformat()
    position.gross_pnl = gross
    position.charges += exit_charges
    position.net_pnl = gross - position.charges
    position.status = "CLOSED"
    position.exit_reason = "MANUAL_SELL"
    return position, "Paper position sold at simulated bid; no broker order was sent."
