"""Upstox market-data access with explicit validation and provenance.

Index OHLC candles are used for charting/technical indicators. Index volume and
OI are not fabricated when the provider does not supply meaningful values.
Futures candles remain the source for traded volume, OI and futures VWAP.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import quote

import pandas as pd
import requests

IST = ZoneInfo("Asia/Kolkata")
API_BASE = "https://api.upstox.com"
INDEX_KEYS = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank",
}
CANDLE_COLUMNS = ["time", "open", "high", "low", "close", "volume", "oi"]


def _headers(token: str) -> dict:
    if not token or not str(token).strip():
        raise ValueError("Upstox access token is missing.")
    return {
        "Accept": "application/json",
        "Authorization": f"Bearer {token.strip()}",
    }


def _request_json(url: str, headers: dict, params: dict | None = None) -> dict:
    try:
        response = requests.get(url, headers=headers, params=params, timeout=20)
        response.raise_for_status()
    except requests.HTTPError as exc:
        status = getattr(exc.response, "status_code", "unknown")
        # Do not include request headers or token in user-facing errors.
        raise RuntimeError(f"Upstox API returned HTTP {status} for {url.split('?')[0]}.") from None
    except requests.RequestException as exc:
        raise RuntimeError(f"Could not connect to Upstox ({type(exc).__name__}).") from None
    try:
        payload = response.json()
    except ValueError:
        raise RuntimeError("Upstox returned a response that was not valid JSON.") from None
    if not isinstance(payload, dict) or payload.get("status") != "success":
        message = payload.get("errors") or payload.get("message") or "Unspecified API error" if isinstance(payload, dict) else "Unexpected response format"
        raise RuntimeError(f"Upstox API did not report success: {message}")
    return payload


def _candles_to_frame(candles: list) -> pd.DataFrame:
    rows = []
    malformed = 0
    for candle in candles:
        if not isinstance(candle, (list, tuple)) or len(candle) < 5:
            malformed += 1
            continue
        values = list(candle[:7])
        values += [None] * (7 - len(values))
        rows.append(values)
    if not rows:
        raise RuntimeError("Upstox returned no structurally valid OHLC candles.")

    df = pd.DataFrame(rows, columns=CANDLE_COLUMNS)
    received_rows = len(df)
    parsed_time = pd.to_datetime(df["time"], errors="coerce", utc=True)
    invalid_timestamp_rows = int(parsed_time.isna().sum())
    df["time"] = parsed_time.dt.tz_convert(IST)
    for col in CANDLE_COLUMNS[1:]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    missing_ohlc_mask = df[["open", "high", "low", "close"]].isna().any(axis=1)
    missing_ohlc_rows = int(missing_ohlc_mask.sum())
    df = df.loc[df["time"].notna() & ~missing_ohlc_mask].copy()

    duplicate_rows = int(df["time"].duplicated(keep="last").sum())
    df = df.drop_duplicates(subset=["time"], keep="last")
    df = df.sort_values("time").reset_index(drop=True)

    invalid_ohlc = (
        (df["open"] <= 0) | (df["high"] <= 0) | (df["low"] <= 0) |
        (df["close"] <= 0) | (df["high"] < df["low"]) |
        (df["high"] < df[["open", "close"]].max(axis=1)) |
        (df["low"] > df[["open", "close"]].min(axis=1))
    )
    invalid_ohlc_rows = int(invalid_ohlc.sum())
    df = df.loc[~invalid_ohlc].reset_index(drop=True)
    if df.empty:
        raise RuntimeError("Upstox candles failed OHLC validation; no usable rows remain.")

    df.attrs["source"] = "Upstox V3 historical + intraday candles"
    df.attrs["timezone"] = "Asia/Kolkata"
    df.attrs["diagnostics"] = {
        "received_rows": received_rows,
        "malformed_rows": malformed,
        "invalid_timestamp_rows": invalid_timestamp_rows,
        "missing_ohlc_rows": missing_ohlc_rows,
        "invalid_ohlc_rows": invalid_ohlc_rows,
        "duplicate_timestamps_removed": duplicate_rows,
        "usable_rows": len(df),
        "missing_volume_rows": int(df["volume"].isna().sum()),
        "zero_volume_rows": int((df["volume"] == 0).sum()),
        "missing_oi_rows": int(df["oi"].isna().sum()),
    }
    return df


def fetch_candle_data(token, instrument_key, interval=5, lookback_days=25):
    """Fetch V3 historical and current-day candles; return validated IST rows."""
    if not instrument_key or not isinstance(instrument_key, str):
        raise ValueError("A valid Upstox instrument key is required.")
    if not isinstance(interval, int) or interval < 1 or interval > 300:
        raise ValueError("Interval must be a whole number from 1 to 300 minutes.")
    if not isinstance(lookback_days, int) or not 1 <= lookback_days <= 30:
        raise ValueError("lookback_days must be between 1 and 30 for minute candles.")

    headers = _headers(token)
    encoded_key = quote(instrument_key, safe="")
    today = datetime.now(IST).date()
    from_date = today - timedelta(days=lookback_days)
    historical_url = (
        f"{API_BASE}/v3/historical-candle/{encoded_key}/minutes/{interval}/"
        f"{today.isoformat()}/{from_date.isoformat()}"
    )
    intraday_url = (
        f"{API_BASE}/v3/historical-candle/intraday/{encoded_key}/minutes/{interval}"
    )

    historical = _request_json(historical_url, headers)
    intraday = _request_json(intraday_url, headers)
    hist_rows = historical.get("data", {}).get("candles", [])
    intra_rows = intraday.get("data", {}).get("candles", [])
    if not isinstance(hist_rows, list) or not isinstance(intra_rows, list):
        raise RuntimeError("Upstox candle response did not contain a valid candles list.")
    df = _candles_to_frame(hist_rows + intra_rows)
    df.attrs["diagnostics"].update({
        "historical_rows_received": len(hist_rows),
        "intraday_rows_received": len(intra_rows),
        "instrument_key": instrument_key,
        "interval_minutes": interval,
        "lookback_days": lookback_days,
        "fetched_at_ist": datetime.now(IST).isoformat(),
    })
    return df


def fetch_index_candles(token, index_name, interval=5, lookback_days=25):
    if index_name not in INDEX_KEYS:
        raise ValueError("Select NIFTY 50 or BANK NIFTY.")
    return fetch_candle_data(token, INDEX_KEYS[index_name], interval, lookback_days)


def fetch_full_market_quote(token: str, instrument_key: str) -> dict:
    """Fetch one instrument's V3 quote snapshot, without inventing missing fields."""
    if not instrument_key or not isinstance(instrument_key, str):
        raise ValueError("A valid Upstox instrument key is required.")
    url = f"{API_BASE}/v3/market-quote/quotes"
    payload = _request_json(url, _headers(token), params={"instrument_key": instrument_key})
    data = payload.get("data") or {}
    if not isinstance(data, dict) or not data:
        raise RuntimeError("Upstox quote response contains no instrument data.")

    quote_data = None
    for item in data.values():
        if isinstance(item, dict) and item.get("instrument_token") == instrument_key:
            quote_data = item
            break
    if quote_data is None:
        quote_data = next((v for v in data.values() if isinstance(v, dict)), None)
    if quote_data is None:
        raise RuntimeError("Upstox quote response has an unrecognised structure.")

    def number(value):
        try:
            result = float(value)
            return result if pd.notna(result) else None
        except (TypeError, ValueError):
            return None

    depth = quote_data.get("depth") if isinstance(quote_data.get("depth"), dict) else {}
    buy_depth = depth.get("buy") if isinstance(depth.get("buy"), list) else []
    sell_depth = depth.get("sell") if isinstance(depth.get("sell"), list) else []

    def best_depth_price(levels):
        for level in levels:
            if isinstance(level, dict):
                price = number(level.get("price"))
                if price is not None and price > 0:
                    return price
        return None

    return {
        "source": "Upstox Full Market Quotes V3",
        "instrument_key": instrument_key,
        "symbol": quote_data.get("symbol"),
        "last_price": number(quote_data.get("last_price")),
        "bid_price": best_depth_price(buy_depth),
        "ask_price": best_depth_price(sell_depth),
        "volume": number(quote_data.get("volume")),
        "average_price": number(quote_data.get("average_price")),
        "oi": number(quote_data.get("oi")),
        "timestamp": quote_data.get("timestamp"),
        "last_trade_time": quote_data.get("last_trade_time"),
        "ohlc": quote_data.get("ohlc") if isinstance(quote_data.get("ohlc"), dict) else {},
        "fetched_at_ist": datetime.now(IST).isoformat(),
    }
