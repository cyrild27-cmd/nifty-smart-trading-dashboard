"""Small, deterministic tick-to-candle state helper; never fabricates volume/OI."""
from __future__ import annotations
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd

IST = ZoneInfo("Asia/Kolkata")
_ALLOWED = {1, 3, 5, 15, 30, 60}

def _tick_time(ltpc: dict, received_at: datetime) -> datetime:
    raw = ltpc.get("ltt") or ltpc.get("timestamp")
    if raw is not None:
        try:
            value = float(raw)
            # Upstox LTPC ltt is commonly epoch milliseconds.
            stamp = datetime.fromtimestamp(value / (1000 if value > 10**11 else 1), tz=IST)
            return stamp
        except (TypeError, ValueError, OverflowError, OSError):
            pass
    return received_at.astimezone(IST)

def apply_ltp_tick(frame: pd.DataFrame, ltpc: dict, timeframe_minutes: int,
                   received_at: datetime | None = None) -> pd.DataFrame:
    """Merge one valid LTP into its time bucket; volume and OI remain unknown."""
    if timeframe_minutes not in _ALLOWED:
        raise ValueError("Tick candles support 1, 3, 5, 15, 30 or 60 minute intervals.")
    try:
        price = float(ltpc.get("ltp"))
    except (TypeError, ValueError):
        raise ValueError("A numeric last-traded price is required.")
    if not pd.notna(price) or price <= 0:
        raise ValueError("A positive finite last-traded price is required.")
    now = received_at or datetime.now(IST)
    tick_time = _tick_time(ltpc, now)
    minute = (tick_time.minute // timeframe_minutes) * timeframe_minutes
    bucket = tick_time.replace(minute=minute, second=0, microsecond=0)
    columns = ["time", "open", "high", "low", "close", "volume", "oi"]
    out = frame.copy() if frame is not None else pd.DataFrame(columns=columns)
    if not out.empty:
        out["time"] = pd.to_datetime(out["time"], errors="coerce")
        same = out.index[out["time"] == bucket]
    else:
        same = []
    if len(same):
        idx = same[-1]
        out.loc[idx, "high"] = max(float(out.loc[idx, "high"]), price)
        out.loc[idx, "low"] = min(float(out.loc[idx, "low"]), price)
        out.loc[idx, "close"] = price
    else:
        row = {"time": bucket, "open": price, "high": price, "low": price,
               "close": price, "volume": float("nan"), "oi": float("nan")}
        out = pd.concat([out, pd.DataFrame([row])], ignore_index=True)
    return out.sort_values("time").drop_duplicates("time", keep="last").reset_index(drop=True)
