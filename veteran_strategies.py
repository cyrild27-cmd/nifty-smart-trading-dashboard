"""Rule-based Indian index strategy research candidates.

These are transparent, testable archetypes inspired by publicly described
trader methods. They are not copied proprietary systems and are not validated
as profitable. Signals are underlying-index direction only, never option-entry
or portfolio-risk approval.
"""
from __future__ import annotations

import pandas as pd

REQUIRED = {"time", "open", "high", "low", "close", "volume", "ema9",
            "ema20", "ema50", "vwap", "rsi14", "atr14",
            "supertrend_direction"}


def _truth(value) -> bool:
    return bool(pd.notna(value) and value)


def evaluate_veteran_strategies(frame: pd.DataFrame) -> dict:
    """Score bullish/bearish strategy archetypes using the last closed candle.

    The newest row is excluded because the REST candle may still be forming.
    Each setup requires at least 4 of 5 confirmations. Missing data never scores.
    """
    if frame is None or not REQUIRED.issubset(frame.columns):
        return {"status": "INSUFFICIENT DATA", "strategies": [],
                "message": "Required OHLCV and indicator fields are unavailable."}
    df = frame.sort_values("time").reset_index(drop=True).copy()
    if len(df) < 55:
        return {"status": "INSUFFICIENT DATA", "strategies": [],
                "message": "At least 55 candles are required; the forming candle is excluded."}
    df = df.iloc[:-1].copy()
    row, prev = df.iloc[-1], df.iloc[-2]
    if row[list(REQUIRED - {"time", "volume"})].isna().any():
        return {"status": "INDICATORS WARMING", "strategies": [],
                "message": "Latest closed candle has missing indicator values."}

    volume_avg = pd.to_numeric(df["volume"], errors="coerce").rolling(20).mean().iloc[-2]
    volume_ratio = (float(row["volume"]) / float(volume_avg)
                    if pd.notna(volume_avg) and volume_avg > 0 else None)
    prior_high = df["high"].rolling(20).max().shift(1).iloc[-1]
    prior_low = df["low"].rolling(20).min().shift(1).iloc[-1]

    # Opening range uses the first three 5-minute candles of the latest session.
    ts = pd.to_datetime(df["time"], errors="coerce")
    same_day = ts.dt.date == ts.iloc[-1].date()
    session = df.loc[same_day]
    opening_range_ready = len(session) >= 4
    opening_high = float(session.iloc[:3]["high"].max()) if opening_range_ready else None
    opening_low = float(session.iloc[:3]["low"].min()) if opening_range_ready else None

    bullish = {
        "trend_pullback": [
            row.close > row.ema50, row.ema9 > row.ema20,
            row.low <= row.ema20 and row.close > row.ema9,
            row.close > row.vwap, row.supertrend_direction > 0 and 50 <= row.rsi14 <= 70,
        ],
        "vwap_reclaim": [
            prev.close <= prev.vwap and row.close > row.vwap,
            row.ema9 > row.ema20, row.supertrend_direction > 0,
            row.rsi14 > 50, volume_ratio is not None and volume_ratio >= 1.2,
        ],
        "opening_range_breakout": [
            opening_range_ready and row.close > opening_high,
            row.close > row.vwap, row.ema9 > row.ema20,
            row.supertrend_direction > 0,
            volume_ratio is not None and volume_ratio >= 1.3,
        ],
        "range_breakout_retest": [
            pd.notna(prior_high) and row.close > prior_high,
            row.close > row.vwap, row.ema9 > row.ema20,
            row.supertrend_direction > 0,
            volume_ratio is not None and volume_ratio >= 1.2,
        ],
    }
    bearish = {
        "trend_pullback": [
            row.close < row.ema50, row.ema9 < row.ema20,
            row.high >= row.ema20 and row.close < row.ema9,
            row.close < row.vwap, row.supertrend_direction < 0 and 30 <= row.rsi14 <= 50,
        ],
        "vwap_rejection": [
            prev.close >= prev.vwap and row.close < row.vwap,
            row.ema9 < row.ema20, row.supertrend_direction < 0,
            row.rsi14 < 50, volume_ratio is not None and volume_ratio >= 1.2,
        ],
        "opening_range_breakdown": [
            opening_range_ready and row.close < opening_low,
            row.close < row.vwap, row.ema9 < row.ema20,
            row.supertrend_direction < 0,
            volume_ratio is not None and volume_ratio >= 1.3,
        ],
        "range_breakdown_retest": [
            pd.notna(prior_low) and row.close < prior_low,
            row.close < row.vwap, row.ema9 < row.ema20,
            row.supertrend_direction < 0,
            volume_ratio is not None and volume_ratio >= 1.2,
        ],
    }
    names = {
        "trend_pullback": "Multi-timeframe trend pullback",
        "vwap_reclaim": "VWAP reclaim + momentum",
        "vwap_rejection": "VWAP rejection + momentum",
        "opening_range_breakout": "Opening-range breakout",
        "opening_range_breakdown": "Opening-range breakdown",
        "range_breakout_retest": "20-candle range breakout",
        "range_breakdown_retest": "20-candle range breakdown",
    }
    rows = []
    for side, setups in (("BULLISH", bullish), ("BEARISH", bearish)):
        for key, checks in setups.items():
            score = sum(_truth(x) for x in checks)
            rows.append({
                "strategy_id": key, "strategy": names[key], "direction": side,
                "score": score, "confirmations": 5, "signal": "CANDIDATE" if score >= 4 else "WAIT",
                "criteria": [bool(_truth(x)) for x in checks],
                "candle_time": str(row.time), "close": float(row.close),
                "volume_ratio": round(volume_ratio, 2) if volume_ratio is not None else None,
            })
    rows.sort(key=lambda x: (x["score"], x["direction"] == "BULLISH"), reverse=True)
    candidates = [x for x in rows if x["signal"] == "CANDIDATE"]
    if len(candidates) == 1:
        overall = candidates[0]["direction"]
    elif len(candidates) > 1 and len({x["direction"] for x in candidates}) == 1:
        overall = candidates[0]["direction"]
    else:
        overall = "CONFLICT" if candidates else "WAIT"
    return {
        "status": "RESEARCH ONLY", "direction": overall,
        "candle_time": str(row.time), "close": float(row.close),
        "volume_ratio": round(volume_ratio, 2) if volume_ratio is not None else None,
        "strategies": rows,
        "message": "Candidate signals are underlying-index research only. They do not approve CE/PE trades, paper entries, or live orders.",
        "methodology": "Closed candles only; 4/5 confirmations; no look-ahead. Opening range requires at least four candles in the current session.",
    }
