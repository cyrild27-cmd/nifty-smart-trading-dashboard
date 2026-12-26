"""Canonical multi-index universe for the next-generation dashboard.
Only verified instrument keys are enabled by default. Other indices are resolved
from a current broker instrument master; keys are never guessed.
"""
from __future__ import annotations
from dataclasses import dataclass
import re
from typing import Iterable, Mapping, Any

@dataclass(frozen=True)
class IndexSpec:
    code: str
    display_name: str
    exchange: str
    segment: str
    aliases: tuple[str, ...]
    instrument_key: str | None = None
    derivatives_expected: bool = False

INDEX_UNIVERSE = (
    IndexSpec("NIFTY50", "NIFTY 50", "NSE", "INDEX", ("NIFTY 50", "NIFTY", "NIFTY50"), "NSE_INDEX|Nifty 50", True),
    IndexSpec("BANKNIFTY", "BANK NIFTY", "NSE", "INDEX", ("NIFTY BANK", "BANK NIFTY", "BANKNIFTY"), "NSE_INDEX|Nifty Bank", True),
    IndexSpec("SENSEX", "SENSEX", "BSE", "INDEX", ("SENSEX", "BSE SENSEX"), None, True),
    IndexSpec("FINNIFTY", "NIFTY FINANCIAL SERVICES", "NSE", "INDEX", ("NIFTY FINANCIAL SERVICES", "FINNIFTY"), None, True),
    IndexSpec("MIDCPNIFTY", "NIFTY MIDCAP SELECT", "NSE", "INDEX", ("NIFTY MIDCAP SELECT", "MIDCPNIFTY"), None, True),
    IndexSpec("NIFTYNEXT50", "NIFTY NEXT 50", "NSE", "INDEX", ("NIFTY NEXT 50", "NIFTYNEXT50"), None, False),
    IndexSpec("NIFTYIT", "NIFTY IT", "NSE", "INDEX", ("NIFTY IT",), None, False),
    IndexSpec("NIFTYAUTO", "NIFTY AUTO", "NSE", "INDEX", ("NIFTY AUTO",), None, False),
    IndexSpec("NIFTYPHARMA", "NIFTY PHARMA", "NSE", "INDEX", ("NIFTY PHARMA",), None, False),
    IndexSpec("NIFTYFMCG", "NIFTY FMCG", "NSE", "INDEX", ("NIFTY FMCG",), None, False),
    IndexSpec("NIFTYMETAL", "NIFTY METAL", "NSE", "INDEX", ("NIFTY METAL",), None, False),
    IndexSpec("NIFTYREALTY", "NIFTY REALTY", "NSE", "INDEX", ("NIFTY REALTY",), None, False),
    IndexSpec("NIFTYENERGY", "NIFTY ENERGY", "NSE", "INDEX", ("NIFTY ENERGY",), None, False),
    IndexSpec("NIFTY500", "NIFTY 500", "NSE", "INDEX", ("NIFTY 500", "NIFTY500"), None, False),
    IndexSpec("INDIAVIX", "INDIA VIX", "NSE", "INDEX", ("INDIA VIX", "VIX"), "NSE_INDEX|India VIX", False),
)

def _normalise(value: Any) -> str:
    return re.sub(r"[^A-Z0-9]+", "", str(value or "").upper())

def list_indexes() -> tuple[IndexSpec, ...]:
    return INDEX_UNIVERSE

def resolve_from_instrument_master(rows: Iterable[Mapping[str, Any]], spec: IndexSpec) -> str | None:
    """Resolve exact exchange + index-name matches; ambiguity fails closed."""
    aliases = {_normalise(spec.display_name), *(_normalise(a) for a in spec.aliases)}
    matches: set[str] = set()
    for row in rows:
        if not isinstance(row, Mapping):
            continue
        exchange = str(row.get("exchange") or row.get("exch") or "").upper()
        segment = str(row.get("segment") or row.get("instrument_type") or "").upper()
        name = row.get("name") or row.get("underlying_symbol") or row.get("trading_symbol") or row.get("symbol")
        key = row.get("instrument_key") or row.get("instrument_token")
        if exchange != spec.exchange or not key:
            continue
        if "INDEX" not in segment and "INDEX" not in str(row.get("instrument_type") or "").upper():
            continue
        if _normalise(name) in aliases:
            matches.add(str(key))
    return next(iter(matches)) if len(matches) == 1 else None

def get_instrument_key(spec: IndexSpec, instrument_master_rows=None) -> str | None:
    if spec.instrument_key:
        return spec.instrument_key
    if instrument_master_rows is None:
        return None
    return resolve_from_instrument_master(instrument_master_rows, spec)

def derivative_eligibility(spec: IndexSpec, contract_rows=None) -> tuple[bool, str]:
    """Index existence is not proof that an option contract is tradable."""
    if not spec.derivatives_expected:
        return False, "Monitoring only; derivatives are not enabled by default."
    if contract_rows is None:
        return False, "Unverified: fetch current contracts and confirm expiry, lot size and liquidity."
    valid = [r for r in contract_rows if isinstance(r, Mapping) and r.get("instrument_key") and r.get("expiry") and r.get("lot_size")]
    if not valid:
        return False, "No verified derivative contracts returned."
    return True, "Contracts returned; still validate expiry, lot size, quote freshness and bid/ask."
