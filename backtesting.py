"""Cost-aware historical research replay for veteran strategy candidates.

This is a directional underlying-index proxy, NOT an options/futures execution
simulator. It enters at the next candle open, uses ATR stop/3R target, applies
round-trip fees and slippage, and conservatively resolves stop before target
when both are touched in one candle.
"""
from __future__ import annotations

import pandas as pd
from veteran_strategies import evaluate_veteran_strategies

STRATEGY_IDS = (
    "trend_pullback", "vwap_reclaim", "opening_range_breakout",
    "range_breakout_retest", "vwap_rejection",
    "opening_range_breakdown", "range_breakdown_retest",
)



def _bar_exit(position: dict, bar: pd.Series) -> tuple[float | None, str | None]:
    """Resolve stop/target touches conservatively; stop wins if both touch."""
    open_price = float(bar["open"])
    high, low = float(bar["high"]), float(bar["low"])
    if position["side"] == "LONG":
        if open_price <= position["stop"]:
            return open_price, "STOP_LOSS"
        if low <= position["stop"]:
            return position["stop"], "STOP_LOSS"
        if high >= position["target"]:
            return position["target"], "TARGET"
    else:
        if open_price >= position["stop"]:
            return open_price, "STOP_LOSS"
        if high >= position["stop"]:
            return position["stop"], "STOP_LOSS"
        if low <= position["target"]:
            return position["target"], "TARGET"
    return None, None


def _metrics(trades: list[dict], initial_cash: float, equity: list[dict]) -> dict:
    pnl = [float(t["net_pnl"]) for t in trades]
    wins = [x for x in pnl if x > 0]
    losses = [x for x in pnl if x < 0]
    gross_profit, gross_loss = sum(wins), abs(sum(losses))
    peak, max_dd = initial_cash, 0.0
    for point in equity:
        peak = max(peak, point["equity"])
        if peak > 0:
            max_dd = max(max_dd, (peak - point["equity"]) / peak * 100)
    return {
        "trades": len(trades), "win_rate_pct": round(len(wins) / len(pnl) * 100, 2) if pnl else 0.0,
        "net_pnl": round(sum(pnl), 2), "profit_factor": round(gross_profit / gross_loss, 3) if gross_loss else (None if not wins else "INF"),
        "max_drawdown_pct": round(max_dd, 2),
        "average_trade": round(sum(pnl) / len(pnl), 2) if pnl else 0.0,
        "average_win": round(sum(wins) / len(wins), 2) if wins else 0.0,
        "average_loss": round(sum(losses) / len(losses), 2) if losses else 0.0,
        "ending_equity": round(equity[-1]["equity"] if equity else initial_cash, 2),
    }


def backtest_veteran_strategy(frame: pd.DataFrame, strategy_id: str,
                              initial_cash: float = 100000.0,
                              risk_pct: float = 0.5,
                              fee_bps: float = 3.0,
                              slippage_bps: float = 5.0,
                              risk_reward: float = 3.0,
                              evaluation_start: int = 55,
                              evaluation_end: int | None = None) -> dict:
    required = {"time", "open", "high", "low", "close", "ema9", "ema20",
                "ema50", "vwap", "rsi14", "atr14", "supertrend_direction",
                "volume"}
    if frame is None or not required.issubset(frame.columns):
        raise ValueError("Backtest requires OHLCV and all veteran-strategy indicator columns.")
    if strategy_id not in STRATEGY_IDS:
        raise ValueError("Unknown strategy identifier.")
    if initial_cash <= 0 or not 0 < risk_pct <= 2 or fee_bps < 0 or slippage_bps < 0 or risk_reward < 1:
        raise ValueError("Invalid capital, risk, costs or risk/reward settings.")
    df = frame.sort_values("time").drop_duplicates("time", keep="last").reset_index(drop=True)
    if len(df) < 80:
        return {"status": "INSUFFICIENT HISTORY", "metrics": {}, "trades": [],
                "message": "At least 80 candles are required for warm-up and out-of-sample evaluation."}

    cash = float(initial_cash)
    position = None
    trades, equity = [], []
    cost_rate = (fee_bps + slippage_bps) / 10000.0
    eval_start = max(55, int(evaluation_start))
    eval_end_exclusive = len(df) if evaluation_end is None else min(len(df), int(evaluation_end))
    eval_last = eval_end_exclusive - 1
    if eval_start >= eval_last:
        raise ValueError("Evaluation window must contain at least one closed signal candle and its next execution candle.")
    # Keep the entire signal and next-candle execution inside this window.
    for i in range(eval_start, eval_last):
        candle = df.iloc[i]
        next_bar = df.iloc[i + 1]
        if position is None:
            # The strategy evaluator excludes the final row, so append the next
            # candle as a forming row: the signal is based strictly on candle i.
            signal = evaluate_veteran_strategies(df.iloc[:i + 2])
            candidate = next((x for x in signal.get("strategies", [])
                              if x["strategy_id"] == strategy_id and x["signal"] == "CANDIDATE"), None)
            if not candidate:
                equity.append({"time": str(candle.time), "equity": cash})
                continue
            side = "LONG" if candidate["direction"] == "BULLISH" else "SHORT"
            entry = float(next_bar.open)
            atr = float(candle.atr14)
            if entry <= 0 or atr <= 0 or pd.isna(atr):
                equity.append({"time": str(candle.time), "equity": cash})
                continue
            stop_distance = atr
            risk_budget = cash * risk_pct / 100.0
            units = min(risk_budget / stop_distance, cash / entry)
            if units <= 0:
                equity.append({"time": str(candle.time), "equity": cash})
                continue
            stop = entry - stop_distance if side == "LONG" else entry + stop_distance
            target = entry + stop_distance * risk_reward if side == "LONG" else entry - stop_distance * risk_reward
            position = {"side": side, "entry_time": str(next_bar.time), "entry": entry,
                        "stop": stop, "target": target, "units": units,
                        "entry_cost": entry * units * cost_rate}
            # The position is opened at this candle's open, so its stop/target
            # must also be checked against this same candle's remaining range.
            exit_price, reason = _bar_exit(position, next_bar)
            if exit_price is not None:
                gross = ((exit_price - position["entry"]) if side == "LONG"
                         else (position["entry"] - exit_price)) * units
                exit_cost = exit_price * units * cost_rate
                net = gross - position["entry_cost"] - exit_cost
                cash += net
                trades.append({**position, "exit_time": str(next_bar.time),
                               "exit": exit_price, "reason": reason,
                               "gross_pnl": round(gross, 2),
                               "costs": round(position["entry_cost"] + exit_cost, 2),
                               "net_pnl": round(net, 2)})
                position = None
                equity.append({"time": str(next_bar.time), "equity": cash})
            else:
                unrealized = ((float(next_bar.close) - entry) if side == "LONG"
                              else (entry - float(next_bar.close))) * units
                equity.append({"time": str(next_bar.time), "equity": cash + unrealized})
        else:
            exit_price, reason = _bar_exit(position, next_bar)
            if position["side"] == "LONG":
                unrealized = (float(next_bar.close) - position["entry"]) * position["units"]
            else:
                unrealized = (position["entry"] - float(next_bar.close)) * position["units"]
            if exit_price is not None:
                gross = ((exit_price - position["entry"]) if position["side"] == "LONG"
                         else (position["entry"] - exit_price)) * position["units"]
                exit_cost = exit_price * position["units"] * cost_rate
                net = gross - position["entry_cost"] - exit_cost
                cash += net
                trades.append({**position, "exit_time": str(next_bar.time),
                               "exit": exit_price, "reason": reason,
                               "gross_pnl": round(gross, 2),
                               "costs": round(position["entry_cost"] + exit_cost, 2),
                               "net_pnl": round(net, 2)})
                position = None
                unrealized = 0.0
            equity.append({"time": str(next_bar.time), "equity": cash + unrealized})
    if position is not None:
        last = df.iloc[eval_last]
        exit_price = float(last.close)
        gross = ((exit_price - position["entry"]) if position["side"] == "LONG"
                 else (position["entry"] - exit_price)) * position["units"]
        exit_cost = exit_price * position["units"] * cost_rate
        net = gross - position["entry_cost"] - exit_cost
        cash += net
        trades.append({**position, "exit_time": str(last.time), "exit": exit_price,
                       "reason": "END_OF_DATA", "gross_pnl": round(gross, 2),
                       "costs": round(position["entry_cost"] + exit_cost, 2),
                       "net_pnl": round(net, 2)})
    equity.append({"time": str(df.iloc[eval_last].time), "equity": cash})
    metrics = _metrics(trades, initial_cash, equity)
    return {
        "status": "RESEARCH COMPLETE" if trades else "NO QUALIFYING TRADES",
        "strategy_id": strategy_id, "metrics": metrics, "trades": trades,
        "equity_curve": equity,
        "settings": {"initial_cash": initial_cash, "risk_pct": risk_pct,
                     "fee_bps_per_side": fee_bps, "slippage_bps_per_side": slippage_bps,
                     "risk_reward": risk_reward, "atr_stop_multiple": 1.0},
        "message": "Underlying-index directional proxy only. Fees and slippage are estimates, not a broker-specific contract cost model. No options premium, futures margin, taxes, expiry decay, IV or Greeks are modelled. Historical results do not predict future returns.",
    }


def compare_veteran_strategies(frame: pd.DataFrame, **settings) -> list[dict]:
    results = []
    for strategy_id in STRATEGY_IDS:
        result = backtest_veteran_strategy(frame, strategy_id, **settings)
        results.append({"strategy_id": strategy_id, "status": result["status"],
                        **result.get("metrics", {})})
    return results
