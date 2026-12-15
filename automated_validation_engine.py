"""Automated, read-only validation for NIFTY/BANK NIFTY feeds."""
from __future__ import annotations

from datetime import time
import math
import pandas as pd

from timestamp_utils import IST, to_ist_series, to_ist_timestamp

OPEN = time(9, 15)
CLOSE = time(15, 30)


def _num(value):
    try:
        n = float(value)
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def _timestamp(value):
    ts = to_ist_timestamp(value)
    return None if pd.isna(ts) else ts


def validate_candles(df, instrument_type="index", now=None, max_age_minutes=20):
    kind = str(instrument_type).lower()
    issues, warnings, checks = [], [], []
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return {"status":"RED", "score":0, "issues":["No candle data available."], "warnings":[], "checks":[], "latest_time":None}
    required = ["time", "open", "high", "low", "close"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        return {"status":"RED", "score":0, "issues":[f"Missing required candle fields: {', '.join(missing)}"], "warnings":[], "checks":[], "latest_time":None}

    d = df.copy()
    d["time"] = to_ist_series(d["time"], index=d.index)
    for c in ["open", "high", "low", "close"]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    bad_time = d["time"].isna()
    invalid = d[required[1:]].isna().any(axis=1) | (d[required[1:]] <= 0).any(axis=1)
    bad_ohlc = (d["high"] < d[["open","low","close"]].max(axis=1)) | (d["low"] > d[["open","high","close"]].min(axis=1))
    if bad_time.any():
        issues.append(f"{int(bad_time.sum())} candle(s) have invalid timestamps.")
    if invalid.any():
        issues.append(f"{int(invalid.sum())} candle(s) have missing/non-positive OHLC values.")
    valid_mask = ~(invalid | bad_time | bad_ohlc)
    if (bad_ohlc & ~bad_time & ~invalid).any():
        issues.append(f"{int((bad_ohlc & ~bad_time & ~invalid).sum())} candle(s) have impossible OHLC relationships.")
    valid = d.loc[valid_mask].sort_values("time")
    if valid["time"].duplicated().any():
        warnings.append("Duplicate candle timestamps detected.")
    latest = valid["time"].max() if not valid.empty else None
    now_ts = _timestamp(now if now is not None else pd.Timestamp.now(tz=IST))
    age = (now_ts-latest).total_seconds()/60 if latest is not None and now_ts is not None else None
    session_open = now_ts is not None and now_ts.weekday() < 5 and OPEN <= now_ts.time() <= CLOSE
    if age is not None and age < -2:
        issues.append("Latest candle timestamp is in the future.")
    elif session_open and age is not None and age > max_age_minutes:
        warnings.append(f"Latest candle is {age:.1f} minutes old during regular-session hours.")
    if kind == "index":
        checks.append(
            "Cash-index volume and VWAP are optional; validate volume/VWAP "
            "from the matching futures feed when available."
        )
    elif kind == "futures":
        for field in ("volume", "oi"):
            if field not in d.columns:
                issues.append(f"Futures {field.upper()} field is missing.")
            else:
                vals = pd.to_numeric(d[field], errors="coerce")
                if vals.isna().any():
                    warnings.append(f"Futures {field.upper()} contains missing values.")
                if (vals < 0).any():
                    issues.append(f"Futures {field.upper()} contains negative values.")
                if (vals == 0).any():
                    warnings.append(f"Futures {field.upper()} contains zero values; verify whether genuine.")
    score = max(0, 100 - 25*len(issues) - 8*len(warnings))
    status = "RED" if issues else ("AMBER" if warnings else "GREEN")
    checks.extend([f"{len(valid)} valid candle(s)", f"Latest candle: {latest.isoformat() if latest is not None else 'unavailable'}", f"Age: {age:.1f} minutes" if age is not None else "Age unavailable"])
    return {"status":status,"score":score,"issues":issues,"warnings":warnings,"checks":checks,"latest_time":latest,"age_minutes":age}


def validate_futures_result(result, now=None, max_age_minutes=20):
    if not isinstance(result, dict):
        return {"status":"RED","score":0,"issues":["Futures result is not a dictionary."],"warnings":[],"checks":[]}
    analysis = result.get("analysis", result)
    if not isinstance(analysis, dict):
        analysis = result
    issues, warnings, checks = [], [], []
    for key, label in (("price","price"),("volume","volume"),("oi","open interest"),("vwap","VWAP")):
        value = _num(analysis.get(key))
        if value is None:
            (warnings if key == "vwap" else issues).append(f"Futures {label} is unavailable or invalid.")
        elif key in ("price",) and value <= 0:
            issues.append("Futures price must be positive.")
        elif key in ("volume", "oi") and value < 0:
            issues.append(f"Futures {label} cannot be negative.")
    pc, oc = _num(analysis.get("price_change")), _num(analysis.get("oi_change"))
    if pc is None:
        warnings.append("Price change unavailable; positioning classification cannot be independently confirmed.")
    if oc is None:
        warnings.append("OI change unavailable; positioning classification cannot be independently confirmed.")
    if pc is not None and oc is not None:
        if oc > 0 and pc > 0: expected = "LONG BUILD-UP"
        elif oc > 0 and pc < 0: expected = "SHORT BUILD-UP"
        elif oc < 0 and pc > 0: expected = "SHORT COVERING"
        elif oc < 0 and pc < 0: expected = "LONG UNWINDING"
        else: expected = "NEUTRAL"
        actual = str(analysis.get("market_signal", analysis.get("signal", ""))).upper()
        if actual and expected not in actual:
            issues.append(f"Position label mismatch: expected {expected}, displayed {actual}.")
        checks.append(f"Price/OI direction agrees with {expected}.")
    p, v = _num(analysis.get("price")), _num(analysis.get("vwap"))
    if p is not None and v is not None:
        expected_vwap = "ABOVE VWAP" if p > v else "BELOW VWAP" if p < v else "AT VWAP"
        actual_vwap = str(analysis.get("vwap_position", "")).upper()
        if actual_vwap and actual_vwap != expected_vwap:
            issues.append(f"VWAP position mismatch: expected {expected_vwap}, displayed {actual_vwap}.")
        checks.append(f"Price is {expected_vwap.lower()}.")
    candles = result.get("candles", result.get("data", analysis.get("candles")))
    candle_report = validate_candles(candles, "futures", now=now, max_age_minutes=max_age_minutes) if isinstance(candles, pd.DataFrame) else None
    if candle_report:
        issues.extend(candle_report["issues"])
        warnings.extend(candle_report["warnings"])
        checks.extend(candle_report["checks"])
    else:
        # The analysis timestamp is still checked if raw candles are unavailable.
        latest = _timestamp(analysis.get("latest_time"))
        current = _timestamp(now if now is not None else pd.Timestamp.now(tz=IST))
        if latest is None:
            warnings.append("Futures candle dataframe and valid latest_time were not supplied for independent freshness validation.")
        elif current is not None:
            age = (current - latest).total_seconds() / 60
            if age < -2:
                issues.append("Futures analysis timestamp is in the future.")
            elif age > max_age_minutes and current.weekday() < 5 and OPEN <= current.time() <= CLOSE:
                warnings.append(f"Futures analysis is {age:.1f} minutes old during regular-session hours.")
    score = max(0, 100-25*len(issues)-8*len(warnings))
    return {"status":"RED" if issues else ("AMBER" if warnings else "GREEN"),"score":score,"issues":issues,"warnings":warnings,"checks":checks}


def run_dashboard_audit(index_data, futures_data, now=None, selected_index=None):
    reports = {}
    for name in ("NIFTY 50", "BANK NIFTY"):
        index_df = index_data.get(name)
        if index_df is None or (isinstance(index_df, pd.DataFrame) and index_df.empty):
            if selected_index and name != selected_index:
                reports[f"{name} index"] = {
                    "status": "AMBER", "score": 0, "issues": [],
                    "warnings": ["This index is not selected; its data has not been loaded."],
                    "checks": [], "latest_time": None,
                }
            else:
                reports[f"{name} index"] = validate_candles(index_df, "index", now=now)
        else:
            reports[f"{name} index"] = validate_candles(index_df, "index", now=now)
        if name in futures_data:
            reports[f"{name} futures"] = validate_futures_result(futures_data[name], now=now)
        else:
            reports[f"{name} futures"] = {"status":"AMBER","score":0,"issues":[],"warnings":["Futures data has not been fetched in this session."],"checks":[]}
    statuses = [r["status"] for r in reports.values()]
    overall = "RED" if "RED" in statuses else ("AMBER" if "AMBER" in statuses else "GREEN")
    generated = _timestamp(now if now is not None else pd.Timestamp.now(tz=IST))
    return {"overall_status":overall,"reports":reports,"generated_at":generated.isoformat() if generated is not None else None}
