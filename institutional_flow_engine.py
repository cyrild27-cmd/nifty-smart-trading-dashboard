"""Daily FII/DII institutional-flow context from Upstox Market Information APIs.

These are daily published aggregates, not intraday order-flow or live participant IDs.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import requests

IST = ZoneInfo("Asia/Kolkata")
BASE_URL = "https://api.upstox.com/v2/market"


def _fetch(url: str, token: str, params: list[tuple[str, str]]) -> dict:
    if not token or not str(token).strip():
        raise ValueError("Upstox access token is missing.")
    try:
        response = requests.get(
            url,
            headers={"Accept": "application/json", "Authorization": f"Bearer {token.strip()}"},
            params=params,
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        raise RuntimeError(f"Institutional-flow API request failed ({type(exc).__name__}).") from None
    except ValueError:
        raise RuntimeError("Institutional-flow API returned invalid JSON.") from None
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise RuntimeError("Institutional-flow API did not return success.")
    return payload


def _records(payload: dict, investor: str) -> list[dict]:
    data = payload.get("data") or {}
    rows = []
    if not isinstance(data, dict):
        return rows
    for segment, values in data.items():
        if not isinstance(values, list):
            continue
        for item in values:
            if not isinstance(item, dict):
                continue
            stamp = pd.to_datetime(item.get("time_stamp"), unit="ms", utc=True, errors="coerce")
            buy = pd.to_numeric(item.get("buy_amount"), errors="coerce")
            sell = pd.to_numeric(item.get("sell_amount"), errors="coerce")
            if pd.isna(stamp) or pd.isna(buy) or pd.isna(sell):
                continue
            rows.append({
                "Date": stamp.tz_convert(IST).date().isoformat(),
                "Investor": investor,
                "Segment": segment,
                "Buy value (₹ crore)": float(buy) / 10_000_000,
                "Sell value (₹ crore)": float(sell) / 10_000_000,
                "Net flow (₹ crore)": (float(buy) - float(sell)) / 10_000_000,
                "Buy contracts": item.get("buy_contracts"),
                "Sell contracts": item.get("sell_contracts"),
                "Long contracts": item.get("total_long_contracts"),
                "Short contracts": item.get("total_short_contracts"),
            })
    return rows


def fetch_institutional_flows(token: str, lookback_days: int = 30) -> dict:
    """Fetch daily FII segments and DII cash data; never describes these as intraday."""
    if not isinstance(lookback_days, int) or not 1 <= lookback_days <= 30:
        raise ValueError("lookback_days must be between 1 and 30.")
    start = (datetime.now(IST).date() - timedelta(days=lookback_days)).isoformat()
    fii_params = [
        ("data_type", "NSE_FO|INDEX_FUTURES"),
        ("data_type", "NSE_FO|INDEX_OPTIONS"),
        ("data_type", "NSE_EQ|CASH"),
        ("interval", "1D"),
        ("from", start),
    ]
    dii_params = [
        ("data_type", "NSE_EQ|CASH"),
        ("interval", "1D"),
        ("from", start),
    ]
    fii = _fetch(f"{BASE_URL}/fii", token, fii_params)
    dii = _fetch(f"{BASE_URL}/dii", token, dii_params)
    rows = _records(fii, "FII") + _records(dii, "DII")
    frame = pd.DataFrame(rows)
    if not frame.empty:
        frame = frame.sort_values(["Date", "Investor", "Segment"], ascending=[False, True, True]).reset_index(drop=True)
    return {
        "data": frame,
        "source": "Upstox Market Information API",
        "fetched_at_ist": datetime.now(IST).isoformat(),
        "disclaimer": "Daily published institutional aggregates; not live intraday buying/selling or proof of market direction.",
    }
