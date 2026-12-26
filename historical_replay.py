"""Deterministic candle-by-candle strategy replay with conservative no-lookahead rules."""
from __future__ import annotations
import pandas as pd

def replay_ema_supertrend(frame: pd.DataFrame, initial_cash: float = 100000.0,
                          quantity: int = 1, risk_reward: float = 3.0) -> dict:
    required = {"time","open","high","low","close","ema9","ema20","supertrend_direction","atr14"}
    if frame is None or not required.issubset(frame.columns):
        raise ValueError("Replay requires validated OHLC candles and EMA/SuperTrend/ATR indicators.")
    if initial_cash <= 0 or quantity <= 0 or risk_reward < 1:
        raise ValueError("Cash, quantity and risk/reward inputs are invalid.")
    df = frame.sort_values("time").reset_index(drop=True)
    trades, cash, position = [], float(initial_cash), None
    # Signals use a fully closed candle and execute at the following candle open.
    for i in range(2, len(df)-1):
        prev, row, nxt = df.iloc[i-1], df.iloc[i], df.iloc[i+1]
        if position is None:
            bullish = prev.ema9 <= prev.ema20 and row.ema9 > row.ema20 and row.supertrend_direction == 1
            bearish = prev.ema9 >= prev.ema20 and row.ema9 < row.ema20 and row.supertrend_direction == -1
            if not (bullish or bearish): continue
            entry = float(nxt.open)
            atr = float(row.atr14) if pd.notna(row.atr14) else 0
            if entry <= 0 or atr <= 0: continue
            stop = entry - atr
            target = entry + atr * risk_reward
            if stop <= 0 or entry * quantity > cash: continue
            position = {"entry_time": nxt.time, "entry": entry, "stop": stop, "target": target, "quantity": quantity}
        else:
            exit_price, reason = None, None
            # If both levels occur in one candle, assume stop hit first.
            if float(nxt.low) <= position["stop"]:
                exit_price, reason = position["stop"], "STOP_LOSS"
            elif float(nxt.high) >= position["target"]:
                exit_price, reason = position["target"], "TARGET"
            if exit_price is not None:
                pnl = (exit_price-position["entry"])*quantity
                cash += pnl
                trades.append({**position, "exit_time":nxt.time, "exit":exit_price, "reason":reason, "gross_pnl":pnl})
                position = None
    return {"initial_cash":float(initial_cash), "ending_cash":cash, "net_pnl":cash-float(initial_cash),
            "trades":trades, "open_position":position,
            "warning":"Simplified OHLC replay: no bid/ask spread, fees, slippage, expiry decay or option execution modelling."}
