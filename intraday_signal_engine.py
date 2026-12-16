"""Intraday early-warning and failed-breakout analysis.

Signals are educational alerts from completed candles, not trade approvals.
Index volume may be unavailable; the engine never fabricates it.
"""
import numpy as np
import pandas as pd


def _signal_direction(signal):
    """Only active watch labels carry direction; failed moves are neutral."""
    if signal == "WATCH BUY PE":
        return "BEARISH"
    if signal == "WATCH BUY CE":
        return "BULLISH"
    return "NEUTRAL"


def analyse_intraday(df, volume_lookback=20, breakout_lookback=10):
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return {"status": "UNAVAILABLE", "direction": "NEUTRAL",
                "signal": "WAIT", "reason": "One-minute candles unavailable.",
                "frame": pd.DataFrame()}

    work = df.copy().sort_values("time").reset_index(drop=True)
    for col in ("open", "high", "low", "close", "volume"):
        if col not in work:
            work[col] = np.nan
        work[col] = pd.to_numeric(work[col], errors="coerce")
    work = work.dropna(subset=["time", "open", "high", "low", "close"]).copy()
    if len(work) < max(volume_lookback + 2, breakout_lookback + 2):
        return {"status": "INSUFFICIENT_DATA", "direction": "NEUTRAL",
                "signal": "WAIT", "reason": "Need more completed one-minute candles.",
                "frame": work}

    # Use completed bars only. Latest row may still be forming.
    work["ema9"] = work["close"].ewm(span=9, adjust=False).mean()
    work["ema20"] = work["close"].ewm(span=20, adjust=False).mean()
    work["prior_low"] = work["low"].shift(1).rolling(breakout_lookback).min()
    work["prior_high"] = work["high"].shift(1).rolling(breakout_lookback).max()
    work["volume_avg"] = work["volume"].shift(1).rolling(volume_lookback).mean()
    work["volume_ratio"] = work["volume"] / work["volume_avg"].replace(0, np.nan)
    work["early_signal"] = "WAIT"
    work["fake_breakout"] = False
    work["signal_reason"] = ""

    # Candidate breakouts require a close beyond the previous range and EMA
    # alignment. Volume is an extra confirmation only when supplied.
    for i in range(1, len(work) - 1):
        row = work.iloc[i]
        prev = work.iloc[i - 1]
        if pd.isna(row["prior_low"]) or pd.isna(row["prior_high"]):
            continue
        vol_ok = pd.isna(row["volume_ratio"]) or row["volume_ratio"] >= 1.5
        bearish = (row["close"] < row["prior_low"] and
                   row["close"] < row["ema9"] < row["ema20"])
        bullish = (row["close"] > row["prior_high"] and
                   row["close"] > row["ema9"] > row["ema20"])
        if bearish and vol_ok:
            work.at[i, "early_signal"] = "WATCH BUY PE"
            work.at[i, "signal_reason"] = "Support-range breakdown with bearish EMA alignment."
        elif bullish and vol_ok:
            work.at[i, "early_signal"] = "WATCH BUY CE"
            work.at[i, "signal_reason"] = "Resistance-range breakout with bullish EMA alignment."

    # A breakout that closes back inside its broken range within the next
    # three completed candles is marked as a failed-breakout warning.
    for i in range(len(work) - 4, 0, -1):
        signal = work.at[i, "early_signal"]
        if signal == "WATCH BUY PE":
            # Exclude the final row: Upstox may still be building that candle.
            # A forming candle must not invalidate a breakout before it closes.
            rebound = work.iloc[i + 1:min(i + 4, len(work) - 1)]
            if not rebound.empty and (rebound["close"] >= work.at[i, "prior_low"]).any():
                work.at[i, "fake_breakout"] = True
                work.at[i, "early_signal"] = "FAILED BREAKDOWN"
        elif signal == "WATCH BUY CE":
            # Exclude the final row: Upstox may still be building that candle.
            rebound = work.iloc[i + 1:min(i + 4, len(work) - 1)]
            if not rebound.empty and (rebound["close"] <= work.at[i, "prior_high"]).any():
                work.at[i, "fake_breakout"] = True
                work.at[i, "early_signal"] = "FAILED BREAKOUT"

    # Current live candidate uses last completed candle only.
    completed = work.iloc[-2]
    signal = str(completed["early_signal"])
    direction = _signal_direction(signal)
    return {
        "status": "AVAILABLE",
        "direction": direction,
        "signal": signal,
        "reason": str(completed["signal_reason"] or
                      "No qualifying range break with EMA alignment on the last completed candle."),
        "last_completed_time": completed["time"],
        "volume_ratio": (float(completed["volume_ratio"])
                         if pd.notna(completed["volume_ratio"]) else None),
        "frame": work,
    }
