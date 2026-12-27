"""Deterministic candle-by-candle directional replay with no-lookahead rules."""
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
    # A closed candle signal is entered at the next candle open.
    for i in range(2, len(df)-1):
        prev, row, nxt = df.iloc[i-1], df.iloc[i], df.iloc[i+1]
        if position is None:
            bullish = prev.ema9 <= prev.ema20 and row.ema9 > row.ema20 and row.supertrend_direction == 1
            bearish = prev.ema9 >= prev.ema20 and row.ema9 < row.ema20 and row.supertrend_direction == -1
            if not (bullish or bearish):
                continue
            entry = float(nxt.open)
            atr = float(row.atr14) if pd.notna(row.atr14) else 0
            if entry <= 0 or atr <= 0 or entry * quantity > cash:
                continue
            side = "LONG" if bullish else "SHORT"
            stop = entry - atr if side == "LONG" else entry + atr
            target = entry + atr * risk_reward if side == "LONG" else entry - atr * risk_reward
            if stop <= 0 or target <= 0:
                continue
            position = {"side":side,"entry_time":nxt.time,"entry":entry,
                        "stop":stop,"target":target,"quantity":quantity}
        else:
            exit_price, reason = None, None
            # Conservative intrabar ordering: if stop and target both touch, stop wins.
            if position["side"] == "LONG":
                if float(nxt.low) <= position["stop"]:
                    exit_price, reason = position["stop"], "STOP_LOSS"
                elif float(nxt.high) >= position["target"]:
                    exit_price, reason = position["target"], "TARGET"
                pnl = (exit_price-position["entry"])*quantity if exit_price is not None else 0.0
            else:
                if float(nxt.high) >= position["stop"]:
                    exit_price, reason = position["stop"], "STOP_LOSS"
                elif float(nxt.low) <= position["target"]:
                    exit_price, reason = position["target"], "TARGET"
                pnl = (position["entry"]-exit_price)*quantity if exit_price is not None else 0.0
            if exit_price is not None:
                cash += pnl
                trades.append({**position,"exit_time":nxt.time,"exit":exit_price,
                               "reason":reason,"gross_pnl":pnl})
                position = None
    return {"initial_cash":float(initial_cash),"ending_cash":cash,"net_pnl":cash-float(initial_cash),
            "trades":trades,"open_position":position,
            "warning":"Simplified index replay: no bid/ask spread, fees, slippage, option premium, expiry decay or live execution modelling."}
