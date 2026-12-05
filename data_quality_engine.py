"""Instrument-aware data quality checks for Indian cash-market candles.

This module never treats index OI as an expected field. For index candles,
volume/OI are informational and are not scored. Session-gap checks are limited
to a single trading date and the regular NSE session to avoid flagging
overnight/weekend closures as missing candles.
"""
from __future__ import annotations

from datetime import time
from zoneinfo import ZoneInfo
import pandas as pd

IST = ZoneInfo("Asia/Kolkata")
SESSION_OPEN = time(9, 15)
SESSION_CLOSE = time(15, 30)


def _as_ist(value):
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        return ts.tz_localize(IST)
    return ts.tz_convert(IST)


def check_data_quality(
    df,
    max_age_minutes=20,
    expected_interval_minutes=5,
    instrument_type="index",
    now=None,
):
    """Return a quality report. instrument_type is 'index' or 'futures'."""
    kind = str(instrument_type or "index").strip().lower()
    if kind not in {"index", "futures"}:
        kind = "index"

    if df is None or df.empty:
        return {"status": "POOR", "score": 0,
                "issues": ["No market data available."], "warnings": [],
                "checks": {"instrument_type": kind}}

    data = df.copy()
    issues, warnings, checks = [], [], {"instrument_type": kind}
    score = 100
    required = ["time", "open", "high", "low", "close"]
    missing = [c for c in required if c not in data.columns]
    if missing:
        return {"status": "POOR", "score": 0,
                "issues": [f"Missing columns: {missing}"],
                "warnings": [], "checks": checks}

    parsed = pd.to_datetime(data["time"], errors="coerce")
    valid_time_mask = parsed.notna()
    checks["invalid_timestamps"] = int((~valid_time_mask).sum())
    if checks["invalid_timestamps"]:
        issues.append(f"{checks['invalid_timestamps']} invalid timestamps found.")
        score -= 20
    data = data.loc[valid_time_mask].copy()
    data["time"] = parsed.loc[valid_time_mask].map(_as_ist)
    if data.empty:
        return {"status": "POOR", "score": 0,
                "issues": ["No valid timestamps available."],
                "warnings": warnings, "checks": checks}

    price_cols = ["open", "high", "low", "close"]
    for col in price_cols:
        data[col] = pd.to_numeric(data[col], errors="coerce")
    invalid_prices = data[price_cols].isna().any(axis=1)
    checks["invalid_price_rows"] = int(invalid_prices.sum())
    if checks["invalid_price_rows"]:
        issues.append(f"{checks['invalid_price_rows']} candles contain invalid prices.")
        score -= 20
    valid = data.loc[~invalid_prices]
    invalid_ohlc = (
        (valid.high < valid.low) | (valid.high < valid.open) |
        (valid.high < valid.close) | (valid.low > valid.open) |
        (valid.low > valid.close) | (valid[price_cols] <= 0).any(axis=1)
    )
    checks["invalid_ohlc_candles"] = int(invalid_ohlc.sum())
    if checks["invalid_ohlc_candles"]:
        issues.append(f"{checks['invalid_ohlc_candles']} candles have invalid OHLC values.")
        score -= 20

    checks["duplicate_candles"] = int(data.time.duplicated().sum())
    if checks["duplicate_candles"]:
        warnings.append(f"{checks['duplicate_candles']} duplicate timestamps found.")
        score -= 10

    # Volume and OI are expected to be meaningful on futures, not on index candles.
    for field, label in (("volume", "volume"), ("oi", "open interest")):
        if kind == "index":
            checks[f"{field}_applicability"] = "not_required_for_index"
            warnings.append(f"{label.title()} is not scored for index candles; use futures data for this measure.")
            continue
        if field not in data.columns:
            checks[f"{field}_availability"] = "missing_column"
            warnings.append(f"Futures {label} column unavailable.")
            score -= 5
            continue
        values = pd.to_numeric(data[field], errors="coerce")
        checks[f"zero_{field}_candles"] = int((values == 0).sum())
        checks[f"missing_{field}_candles"] = int(values.isna().sum())
        if values.isna().any():
            warnings.append(f"{int(values.isna().sum())} futures candles have missing {label}.")
            score -= 5
        if (values == 0).any():
            warnings.append(f"{int((values == 0).sum())} futures candles have zero {label}.")
            score -= 5

    checks["candle_count"] = len(data)
    if len(data) < 20:
        issues.append("Insufficient candles for reliable analysis.")
        score -= 20
    elif len(data) < 200:
        warnings.append("Less than 200 candles available; EMA200 analysis may be less reliable.")
        score -= 5

    # Only inspect gaps between candles on the same date, within regular session.
    ordered = data[["time"]].drop_duplicates().sort_values("time")
    gaps_found = []
    times = list(ordered.time)
    for previous, current in zip(times, times[1:]):
        if previous.date() != current.date():
            continue
        if not (SESSION_OPEN <= previous.time() <= SESSION_CLOSE and
                SESSION_OPEN <= current.time() <= SESSION_CLOSE):
            continue
        gap = (current - previous).total_seconds() / 60
        if gap > expected_interval_minutes * 2:
            gaps_found.append((previous, current, gap))
    checks["unusual_time_gaps"] = len(gaps_found)
    if gaps_found:
        warnings.append(f"{len(gaps_found)} possible missing intraday candle gaps detected within market sessions.")

    latest = data.time.max()
    current_time = _as_ist(now if now is not None else pd.Timestamp.now(tz=IST))
    age = (current_time - latest).total_seconds() / 60
    checks["latest_candle_time"] = str(latest)
    checks["data_age_minutes"] = round(age, 2)
    checks["market_session_status"] = (
        "OPEN" if current_time.weekday() < 5 and SESSION_OPEN <= current_time.time() <= SESSION_CLOSE
        else "CLOSED_OR_OUTSIDE_REGULAR_HOURS"
    )
    if age < -2:
        warnings.append("Latest candle timestamp is in the future; verify the source clock/timezone.")
        score -= 10
    elif checks["market_session_status"] == "OPEN" and age > max_age_minutes:
        warnings.append("Market session is open but the latest candle is older than the freshness limit.")
        score -= 15
    else:
        warnings.append("Market is outside regular session hours; latest available candle is not automatically treated as stale.")

    score = max(0, min(100, score))
    status = "GOOD" if score >= 85 and not issues else ("WARNING" if score >= 60 and not issues else "POOR")
    return {"status": status, "score": score, "issues": issues,
            "warnings": warnings, "checks": checks}


def get_data_quality_summary(report):
    if not report:
        return "DATA QUALITY UNAVAILABLE"
    return f"DATA QUALITY: {report.get('status', 'UNKNOWN')} | SCORE: {report.get('score', 0)}/100"
