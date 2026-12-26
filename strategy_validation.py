"""Chronological holdout validation for the index-direction signal only.

This does not validate option premium execution, Greeks, spread, expiry decay,
or fill quality. It can never approve live orders or paper-option risk by itself.
"""
from __future__ import annotations
import math
import pandas as pd
from historical_replay import replay_ema_supertrend

MIN_CANDLES = 300
MIN_CLOSED_TRADES = 10


def validate_index_strategy_out_of_sample(frame: pd.DataFrame) -> dict:
    required = {"time", "open", "high", "low", "close", "ema9", "ema20",
                "supertrend_direction", "atr14"}
    if frame is None or not required.issubset(frame.columns):
        return {"status": "NOT RUN", "approved": False,
                "message": "Required OHLC and technical columns are unavailable.",
                "validation_scope": "Underlying index direction only; not option execution."}
    clean = frame.sort_values("time").dropna(subset=["open","high","low","close"]).reset_index(drop=True)
    if len(clean) < MIN_CANDLES:
        return {"status": "INSUFFICIENT DATA", "approved": False,
                "candles": len(clean), "required_candles": MIN_CANDLES,
                "message": "At least 300 chronological candles are required for a holdout review.",
                "validation_scope": "Underlying index direction only; not option execution."}
    split = int(len(clean) * 0.70)
    holdout = clean.iloc[split:].reset_index(drop=True)
    result = replay_ema_supertrend(holdout, initial_cash=100000.0, quantity=1, risk_reward=3.0)
    trades = result["trades"]
    if len(trades) < MIN_CLOSED_TRADES:
        return {"status": "INSUFFICIENT TRADES", "approved": False,
                "training_candles": split, "holdout_candles": len(holdout),
                "closed_trades": len(trades),
                "message": f"Only {len(trades)} closed holdout trades; at least {MIN_CLOSED_TRADES} are required.",
                "validation_scope": "Underlying index direction only; not option execution."}
    pnls = [float(t["gross_pnl"]) for t in trades]
    gross_profit = sum(x for x in pnls if x > 0)
    gross_loss = abs(sum(x for x in pnls if x < 0))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else (math.inf if gross_profit > 0 else 0.0)
    equity = 100000.0
    peak = equity
    max_drawdown = 0.0
    for pnl in pnls:
        equity += pnl
        peak = max(peak, equity)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - equity) / peak)
    net = float(result["net_pnl"])
    passed = net > 0 and profit_factor >= 1.20 and max_drawdown <= 0.10
    return {
        "status": "PASS" if passed else "FAIL",
        "approved": False,
        "training_candles": split,
        "holdout_candles": len(holdout),
        "closed_trades": len(trades),
        "net_pnl_points": net,
        "profit_factor": None if math.isinf(profit_factor) else profit_factor,
        "max_drawdown_pct": max_drawdown * 100,
        "message": ("Index signal passed the fixed holdout research thresholds; this is not an option-execution approval."
                    if passed else "Index signal did not meet all fixed holdout thresholds."),
        "validation_scope": "Underlying index direction only; option premiums, spread, charges, slippage, Greeks and expiry decay are not modelled.",
    }
