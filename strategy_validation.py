"""Chronological walk-forward validation for the fixed index-direction strategy.

The validation uses expanding historical context and three untouched forward
windows. Parameters are fixed in advance; no parameter optimisation is done on
the holdout windows. This validates only the underlying index proxy, never
option execution or paper-trade eligibility.
"""
from __future__ import annotations

import math
import pandas as pd

from backtesting import backtest_veteran_strategy

MIN_CANDLES = 600
MIN_TRADES = 15
FOLD_COUNT = 3
WARMUP_CANDLES = 80


def validate_index_strategy_out_of_sample(frame: pd.DataFrame) -> dict:
    required = {
        "time", "open", "high", "low", "close", "ema9", "ema20",
        "ema50", "vwap", "rsi14", "atr14", "supertrend_direction", "volume",
    }
    scope = (
        "Three chronological expanding-context walk-forward windows; fixed "
        "trend-pullback strategy; underlying index proxy only. Not option execution."
    )
    if frame is None or not required.issubset(frame.columns):
        return {"status": "NOT RUN", "approved": False,
                "message": "Required OHLCV and technical columns are unavailable.",
                "validation_scope": scope}
    clean = (frame.sort_values("time").drop_duplicates("time", keep="last")
             .dropna(subset=["open", "high", "low", "close"]).reset_index(drop=True))
    if len(clean) < MIN_CANDLES:
        return {"status": "INSUFFICIENT DATA", "approved": False,
                "candles": len(clean), "required_candles": MIN_CANDLES,
                "message": f"At least {MIN_CANDLES} chronological candles are required.",
                "validation_scope": scope}

    first_test = max(WARMUP_CANDLES, int(len(clean) * 0.50))
    remaining = len(clean) - first_test
    if remaining < FOLD_COUNT * 80:
        return {"status": "INSUFFICIENT DATA", "approved": False,
                "candles": len(clean), "message": "Not enough candles for three meaningful forward windows.",
                "validation_scope": scope}
    boundaries = [first_test + round(remaining * i / FOLD_COUNT)
                  for i in range(FOLD_COUNT + 1)]
    capital = 100000.0
    all_trades: list[dict] = []
    fold_rows: list[dict] = []
    equity_points: list[dict] = []
    for fold in range(FOLD_COUNT):
        start, end = boundaries[fold], boundaries[fold + 1]
        if end - start < 80:
            return {"status": "INSUFFICIENT DATA", "approved": False,
                    "message": "A forward window is too short for a reliable replay.",
                    "validation_scope": scope}
        result = backtest_veteran_strategy(
            clean, "trend_pullback", initial_cash=capital,
            risk_pct=0.5, fee_bps=3.0, slippage_bps=5.0,
            risk_reward=3.0, evaluation_start=start, evaluation_end=end,
        )
        metrics = result.get("metrics", {})
        fold_trades = result.get("trades", [])
        all_trades.extend(fold_trades)
        capital = float(metrics.get("ending_equity", capital))
        fold_rows.append({
            "fold": fold + 1, "start": str(clean.iloc[start]["time"]),
            "end": str(clean.iloc[end - 1]["time"]),
            "candles": end - start, "closed_trades": len(fold_trades),
            "net_pnl": float(metrics.get("net_pnl", 0.0)),
            "profit_factor": metrics.get("profit_factor"),
            "max_drawdown_pct": float(metrics.get("max_drawdown_pct", 0.0)),
        })
        for point in result.get("equity_curve", []):
            equity_points.append(point)

    pnls = [float(trade["net_pnl"]) for trade in all_trades]
    wins = [p for p in pnls if p > 0]
    losses = [p for p in pnls if p < 0]
    gross_profit, gross_loss = sum(wins), abs(sum(losses))
    profit_factor = (gross_profit / gross_loss if gross_loss > 0
                     else (math.inf if gross_profit > 0 else 0.0))
    peak, max_drawdown = 100000.0, 0.0
    running = 100000.0
    for pnl in pnls:
        running += pnl
        peak = max(peak, running)
        if peak > 0:
            max_drawdown = max(max_drawdown, (peak - running) / peak)
    net = sum(pnls)
    folds_with_trades = sum(row["closed_trades"] > 0 for row in fold_rows)
    passed = (
        len(pnls) >= MIN_TRADES and folds_with_trades == FOLD_COUNT
        and net > 0 and profit_factor >= 1.20 and max_drawdown <= 0.10
    )
    return {
        "status": "PASS" if passed else "FAIL",
        "approved": False,
        "method": "EXPANDING WALK-FORWARD · 3 FORWARD WINDOWS",
        "strategy": "trend_pullback",
        "training_context_candles": first_test,
        "folds": fold_rows,
        "closed_trades": len(all_trades),
        "folds_with_trades": folds_with_trades,
        "net_pnl_points_proxy": round(net, 2),
        "profit_factor": None if math.isinf(profit_factor) else round(profit_factor, 3),
        "max_drawdown_pct": round(max_drawdown * 100, 2),
        "minimum_trades_required": MIN_TRADES,
        "message": (
            "The fixed index strategy met all predeclared walk-forward research thresholds."
            if passed else "The strategy did not meet every predeclared walk-forward threshold; paper approval remains closed."
        ),
        "validation_scope": scope + " Costs are simplified index-proxy estimates; option premiums, bid/ask, Greeks, expiry decay, taxes and actual fills are excluded.",
    }
