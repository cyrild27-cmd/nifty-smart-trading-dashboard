"""Daily Upstox instrument-master loader and exact index/option resolver.

The official BOD JSON is gzip-compressed. Keys and lot sizes are always taken
from the current file; ambiguous matches fail closed.
"""
from __future__ import annotations
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any
import gzip
import io
import json
import requests

BOD_URLS = {
    "NSE": "https://assets.upstox.com/market-quote/instruments/exchange/NSE.json.gz",
    "BSE": "https://assets.upstox.com/market-quote/instruments/exchange/BSE.json.gz",
}
TIMEOUT = (5, 25)

def load_instrument_master(exchange: str, *, session=None) -> tuple[list[dict], str]:
    exchange = str(exchange).upper()
    if exchange not in BOD_URLS:
        raise ValueError("Only NSE and BSE instrument masters are supported.")
    client = session or requests
    response = client.get(BOD_URLS[exchange], timeout=TIMEOUT)
    response.raise_for_status()
    raw = response.content
    try:
        decoded = gzip.decompress(raw)
    except OSError:
        decoded = raw
    payload = json.loads(decoded.decode("utf-8"))
    if not isinstance(payload, list):
        raise ValueError("Unexpected instrument-master format; expected a JSON list.")
    rows = [r for r in payload if isinstance(r, dict)]
    if not rows:
        raise ValueError("Instrument master was empty.")
    return rows, datetime.now(timezone.utc).isoformat()

def resolve_index(rows: list[dict], *, exchange: str, aliases: tuple[str, ...]) -> dict | None:
    wanted = {''.join(ch for ch in a.upper() if ch.isalnum()) for a in aliases}
    matches = []
    for row in rows:
        if str(row.get("exchange", "")).upper() != exchange.upper():
            continue
        if str(row.get("segment", "")).upper() not in {"NSE_INDEX", "BSE_INDEX"}:
            continue
        if str(row.get("instrument_type", "")).upper() != "INDEX":
            continue
        names = [row.get("name"), row.get("trading_symbol"), row.get("short_name")]
        normalized = {''.join(ch for ch in str(n or "").upper() if ch.isalnum()) for n in names}
        if wanted & normalized and row.get("instrument_key"):
            matches.append(row)
    unique = {r["instrument_key"]: r for r in matches}
    return next(iter(unique.values())) if len(unique) == 1 else None

def resolve_option_contract(rows: list[dict], *, underlying_key: str, expiry: str,
                            strike: float, option_type: str) -> dict | None:
    option_type = option_type.upper()
    if option_type not in {"CE", "PE"}:
        raise ValueError("Option type must be CE or PE.")
    matches = []
    for row in rows:
        if row.get("underlying_key") != underlying_key:
            continue
        if str(row.get("instrument_type", "")).upper() != option_type:
            continue
        if str(row.get("expiry", "")) != str(expiry):
            continue
        try:
            if float(row.get("strike_price")) != float(strike):
                continue
        except (TypeError, ValueError):
            continue
        if row.get("instrument_key") and row.get("lot_size"):
            matches.append(row)
    unique = {r["instrument_key"]: r for r in matches}
    return next(iter(unique.values())) if len(unique) == 1 else None
