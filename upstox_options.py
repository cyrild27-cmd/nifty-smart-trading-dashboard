"""Fail-closed Upstox option-contract and option-chain reader.

Read-only market-data integration. Contract expiry, strike, instrument key and
lot size are always sourced from the broker response; no values are inferred.
"""
from __future__ import annotations
from datetime import date
from typing import Any
import requests

CONTRACT_URL = "https://api.upstox.com/v2/option/contract"
CHAIN_URL = "https://api.upstox.com/v2/option/chain"
TIMEOUT = (5, 20)


def _get_data(response: Any) -> list[dict]:
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or payload.get("status") != "success":
        raise RuntimeError("Upstox returned an unsuccessful option-data response.")
    rows = payload.get("data")
    if not isinstance(rows, list):
        raise RuntimeError("Upstox option-data response did not contain a data list.")
    return [row for row in rows if isinstance(row, dict)]


def fetch_option_contracts(access_token: str, underlying_key: str, *, session=None) -> list[dict]:
    token, key = str(access_token or "").strip(), str(underlying_key or "").strip()
    if not token or not key:
        raise ValueError("A protected Upstox token and resolved underlying instrument key are required.")
    client = session or requests
    response = client.get(
        CONTRACT_URL,
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        params={"instrument_key": key},
        timeout=TIMEOUT,
    )
    rows = _get_data(response)
    valid = []
    for row in rows:
        if row.get("underlying_key") != key:
            continue
        if row.get("instrument_type") not in {"CE", "PE"}:
            continue
        try:
            expiry = date.fromisoformat(str(row.get("expiry")))
            strike = float(row.get("strike_price"))
            lot = int(row.get("lot_size"))
        except (TypeError, ValueError):
            continue
        if expiry < date.today() or strike <= 0 or lot <= 0 or not row.get("instrument_key"):
            continue
        valid.append({**row, "_expiry_date": expiry})
    if not valid:
        raise RuntimeError("No valid, unexpired option contracts were returned for this underlying.")
    return valid


def fetch_option_chain(access_token: str, underlying_key: str, expiry: str, *, session=None) -> list[dict]:
    token, key = str(access_token or "").strip(), str(underlying_key or "").strip()
    expiry = str(expiry or "").strip()
    if not token or not key or not expiry:
        raise ValueError("Token, resolved underlying key and selected expiry are required.")
    try:
        date.fromisoformat(expiry)
    except ValueError as exc:
        raise ValueError("Expiry must be a broker-provided YYYY-MM-DD date.") from exc
    client = session or requests
    response = client.get(
        CHAIN_URL,
        headers={"Accept": "application/json", "Authorization": f"Bearer {token}"},
        params={"instrument_key": key, "expiry_date": expiry},
        timeout=TIMEOUT,
    )
    rows = _get_data(response)
    return [row for row in rows if row.get("underlying_key") == key and str(row.get("expiry")) == expiry]


def option_chain_frame(rows: list[dict]):
    import pandas as pd
    records = []
    for row in rows:
        call, put = row.get("call_options") or {}, row.get("put_options") or {}
        cm, pm = call.get("market_data") or {}, put.get("market_data") or {}
        cg, pg = call.get("option_greeks") or {}, put.get("option_greeks") or {}
        records.append({
            "Strike": row.get("strike_price"),
            "Spot": row.get("underlying_spot_price"),
            "PCR": row.get("pcr"),
            "CE Key": call.get("instrument_key"),
            "CE LTP": cm.get("ltp"), "CE Bid": cm.get("bid_price"),
            "CE Ask": cm.get("ask_price"), "CE Bid Qty": cm.get("bid_qty"),
            "CE Ask Qty": cm.get("ask_qty"), "CE Volume": cm.get("volume"),
            "CE OI": cm.get("oi"), "CE Δ": cg.get("delta"),
            "CE Θ": cg.get("theta"), "CE IV": cg.get("iv"),
            "PE Key": put.get("instrument_key"),
            "PE LTP": pm.get("ltp"), "PE Bid": pm.get("bid_price"),
            "PE Ask": pm.get("ask_price"), "PE Bid Qty": pm.get("bid_qty"),
            "PE Ask Qty": pm.get("ask_qty"), "PE Volume": pm.get("volume"),
            "PE OI": pm.get("oi"), "PE Δ": pg.get("delta"),
            "PE Θ": pg.get("theta"), "PE IV": pg.get("iv"),
        })
    frame = pd.DataFrame(records)
    if frame.empty:
        raise RuntimeError("The selected expiry returned no option-chain strikes.")
    frame["Strike"] = pd.to_numeric(frame["Strike"], errors="coerce")
    frame = frame.dropna(subset=["Strike"]).sort_values("Strike").reset_index(drop=True)
    if frame.empty:
        raise RuntimeError("No valid strike prices were present in the broker response.")
    return frame
