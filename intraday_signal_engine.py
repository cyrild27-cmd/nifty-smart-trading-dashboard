"""Intraday early-warning and failed-breakout analysis.

Signals are educational alerts from completed candles, not trade approvals.
Index volume may be unavailable; the engine never fabricates it.
"""
import numpy as np
import pandas as pd


def _signal_direction(signal):
    """Early watch and breakout candidates carry direction; failed moves do not."""
    if signal in {"PREPARE PE", "WATCH BUY PE"}:
        return "BEARISH"
    if signal in {"PREPARE CE", "WATCH BUY CE"}:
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
    work["atr14"] = (work["high"] - work["low"]).rolling(14).mean()
    work["early_signal"] = "WAIT"
    work["fake_breakout"] = False
    work["signal_reason"] = ""

    # Two-stage alerts: PREPARE is proximity + momentum before a range break;
    # WATCH BUY is a completed close beyond the range. Missing index volume is
    # never treated as confirmation and does not block a clearly labelled watch.
    for i in range(max(2, breakout_lookback), len(work) - 1):
        row = work.iloc[i]
        if pd.isna(row["prior_low"]) or pd.isna(row["prior_high"]):
            continue
        atr = row["atr14"]
        if pd.isna(atr) or atr <= 0:
            atr = row["high"] - row["low"]
        if pd.isna(atr) or atr <= 0:
            continue
        ema_rising = row["ema9"] > work["ema9"].iloc[i - 2]
        ema_falling = row["ema9"] < work["ema9"].iloc[i - 2]
        bullish_alignment = row["ema9"] > row["ema20"] and ema_rising
        bearish_alignment = row["ema9"] < row["ema20"] and ema_falling
        near_resistance = 0 <= row["prior_high"] - row["close"] <= 0.35 * atr
        near_support = 0 <= row["close"] - row["prior_low"] <= 0.35 * atr

        if row["close"] > row["prior_high"] and bullish_alignment:
            work.at[i, "early_signal"] = "WATCH BUY CE"
            work.at[i, "signal_reason"] = "Completed resistance breakout with bullish EMA momentum."
        elif row["close"] < row["prior_low"] and bearish_alignment:
            work.at[i, "early_signal"] = "WATCH BUY PE"
            work.at[i, "signal_reason"] = "Completed support breakdown with bearish EMA momentum."
        elif near_resistance and bullish_alignment:
            work.at[i, "early_signal"] = "PREPARE CE"
            work.at[i, "signal_reason"] = "Price is approaching prior resistance with bullish EMA momentum; breakout not yet confirmed."
        elif near_support and bearish_alignment:
            work.at[i, "early_signal"] = "PREPARE PE"
            work.at[i, "signal_reason"] = "Price is approaching prior support with bearish EMA momentum; breakdown not yet confirmed."

    # A breakout that closes back inside its broken range within the next
    # three completed candles is marked as a failed-breakout warning.
    for i in range(len(work) - 4, 0, -1):
        signal = work.at[i, "early_signal"]
        if signal in {"WATCH BUY PE", "PREPARE PE"}:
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
                      "No pre-break proximity or confirmed range break on the last completed candle."),
        "last_completed_time": completed["time"],
        "volume_ratio": (float(completed["volume_ratio"])
                         if pd.notna(completed["volume_ratio"]) else None),
        "frame": work,
    }
