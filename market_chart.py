"""Verified Upstox V3 candle retrieval and technical indicator calculations."""
from __future__ import annotations
from datetime import datetime, timedelta
from urllib.parse import quote
from zoneinfo import ZoneInfo
import requests
import pandas as pd
import numpy as np

BASE = "https://api.upstox.com/v3/historical-candle"
IST = ZoneInfo("Asia/Kolkata")
TIMEOUT = (5, 25)


def _decode(payload):
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise RuntimeError("Upstox candle API returned an unsuccessful response.")
    data = payload.get("data") or {}
    candles = data.get("candles") if isinstance(data, dict) else None
    if not isinstance(candles, list):
        raise RuntimeError("Upstox candle response does not contain a candles list.")
    rows = []
    for item in candles:
        if not isinstance(item, (list, tuple)) or len(item) < 6:
            continue
        rows.append({
            "time": item[0], "open": item[1], "high": item[2],
            "low": item[3], "close": item[4], "volume": item[5],
            "oi": item[6] if len(item) > 6 else None,
        })
    frame = pd.DataFrame(rows)
    if frame.empty:
        return frame
    frame["time"] = pd.to_datetime(frame["time"], errors="coerce", utc=True).dt.tz_convert(IST)
    for col in ("open", "high", "low", "close", "volume", "oi"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    frame = frame.dropna(subset=["time", "open", "high", "low", "close"])
    frame = frame[(frame["high"] >= frame[["open", "close"]].max(axis=1)) &
                  (frame["low"] <= frame[["open", "close"]].min(axis=1)) &
                  (frame["high"] >= frame["low"])]
    return frame.drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)


def fetch_upstox_candles(access_token: str, instrument_key: str, interval: str = "5",
                         *, session=None, now: datetime | None = None) -> tuple[pd.DataFrame, str]:
    token = str(access_token or "").strip()
    key = str(instrument_key or "").strip()
    interval = str(interval)
    if not token or not key:
        raise ValueError("Protected Upstox token and resolved instrument key are required.")
    if interval not in {"1", "3", "5", "15", "30", "60", "1D"}:
        raise ValueError("Unsupported chart timeframe.")
    client = session or requests
    headers = {"Accept": "application/json", "Authorization": f"Bearer {token}"}
    encoded_key = quote(key, safe="")
    current = (now or datetime.now(IST)).astimezone(IST)
    frames = []
    source_parts = []

    if interval != "1D":
        intraday_url = f"{BASE}/intraday/{encoded_key}/minutes/{interval}"
        response = client.get(intraday_url, headers=headers, timeout=TIMEOUT)
        try:
            intraday = _decode(response.json()) if response.status_code == 200 else pd.DataFrame()
        except (ValueError, RuntimeError):
            intraday = pd.DataFrame()
        if not intraday.empty:
            frames.append(intraday)
            source_parts.append("current-session intraday API")

    if interval == "1D":
        unit, api_interval, lookback = "days", "1", 365
    else:
        unit, api_interval = "minutes", interval
        lookback = 30 if int(interval) <= 15 else 90
    to_date = current.date()
    from_date = to_date - timedelta(days=lookback)
    historical_url = (f"{BASE}/{encoded_key}/{unit}/{api_interval}/"
                      f"{to_date.isoformat()}/{from_date.isoformat()}")
    response = client.get(historical_url, headers=headers, timeout=TIMEOUT)
    response.raise_for_status()
    historical = _decode(response.json())
    if not historical.empty:
        frames.append(historical)
        source_parts.append("historical candle API")

    if not frames:
        raise RuntimeError("Upstox returned no candles for this instrument and timeframe.")
    result = pd.concat(frames, ignore_index=True)
    result = result.drop_duplicates("time", keep="last").sort_values("time").reset_index(drop=True)
    if result.empty:
        raise RuntimeError("No valid OHLC candles remained after validation.")
    source = " + ".join(dict.fromkeys(source_parts))
    return result, source


def add_technical_indicators(frame: pd.DataFrame) -> pd.DataFrame:
    if frame is None or frame.empty:
        raise ValueError("Cannot calculate indicators without validated candles.")
    df = frame.copy().sort_values("time").reset_index(drop=True)
    close, high, low = df["close"], df["high"], df["low"]
    for period in (9, 20, 50, 200):
        df[f"ema{period}"] = close.ewm(span=period, adjust=False, min_periods=period).mean()
    df["bb_mid"] = close.rolling(20, min_periods=20).mean()
    bb_std = close.rolling(20, min_periods=20).std(ddof=0)
    df["bb_upper"] = df["bb_mid"] + 2 * bb_std
    df["bb_lower"] = df["bb_mid"] - 2 * bb_std
    delta = close.diff()
    gain, loss = delta.clip(lower=0), -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    avg_loss = loss.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    # Handle edge cases explicitly: no losses => 100 when gains exist;
    # a completely flat lookback => neutral 50, not NaN.
    rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100.0)
    rsi = rsi.mask((avg_loss == 0) & (avg_gain == 0), 50.0)
    df["rsi14"] = rsi
    ema12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False, min_periods=9).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]
    previous_close = close.shift(1)
    true_range = pd.concat([(high-low), (high-previous_close).abs(),
                            (low-previous_close).abs()], axis=1).max(axis=1)
    df["atr14"] = true_range.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    typical = (high + low + close) / 3
    volume = pd.to_numeric(df["volume"], errors="coerce").fillna(0)
    # Intraday VWAP must reset at each exchange-local trading date.
    # A cumulative value across multiple fetched sessions is not a valid
    # session VWAP and can create misleading reclaim/rejection signals.
    session_dates = pd.to_datetime(df["time"], errors="coerce").dt.date
    pv = typical * volume
    cumulative_pv = pv.groupby(session_dates, sort=False).cumsum()
    cumulative_volume = volume.groupby(session_dates, sort=False).cumsum()
    df["vwap"] = cumulative_pv / cumulative_volume.replace(0, np.nan)
    # Classic SuperTrend (10, 3); ATR uses Wilder smoothing.
    atr10 = true_range.ewm(alpha=1/10, adjust=False, min_periods=10).mean()
    midpoint = (high + low) / 2
    upper_basic, lower_basic = midpoint + 3*atr10, midpoint - 3*atr10
    upper, lower = upper_basic.copy(), lower_basic.copy()
    trend = pd.Series(index=df.index, dtype="float64")
    st_line = pd.Series(index=df.index, dtype="float64")
    for i in range(len(df)):
        if i == 0 or pd.isna(atr10.iloc[i]):
            trend.iloc[i] = np.nan
            continue
        if i > 1:
            if pd.isna(upper.iloc[i-1]):
                upper.iloc[i] = upper_basic.iloc[i]
            else:
                upper.iloc[i] = (upper_basic.iloc[i] if upper_basic.iloc[i] < upper.iloc[i-1]
                                 or close.iloc[i-1] > upper.iloc[i-1] else upper.iloc[i-1])
            if pd.isna(lower.iloc[i-1]):
                lower.iloc[i] = lower_basic.iloc[i]
            else:
                lower.iloc[i] = (lower_basic.iloc[i] if lower_basic.iloc[i] > lower.iloc[i-1]
                                 or close.iloc[i-1] < lower.iloc[i-1] else lower.iloc[i-1])
        prior_trend = trend.iloc[i-1]
        if pd.isna(prior_trend):
            trend.iloc[i] = 1 if close.iloc[i] >= midpoint.iloc[i] else -1
        elif prior_trend == 1:
            trend.iloc[i] = -1 if close.iloc[i] < lower.iloc[i] else 1
        else:
            trend.iloc[i] = 1 if close.iloc[i] > upper.iloc[i] else -1
        st_line.iloc[i] = lower.iloc[i] if trend.iloc[i] == 1 else upper.iloc[i]
    df["supertrend"] = st_line
    df["supertrend_direction"] = trend
    return df
