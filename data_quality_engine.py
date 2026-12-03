import pandas as pd
import numpy as np


# ==========================================================
# DATA QUALITY ENGINE
# ==========================================================

def check_data_quality(
    df,
    max_age_minutes=20,
    expected_interval_minutes=5
):

    if df is None or df.empty:

        return {
            "status": "POOR",
            "score": 0,
            "issues": ["No market data available."],
            "warnings": [],
            "checks": {}
        }

    data = df.copy()

    issues = []
    warnings = []

    checks = {}

    score = 100

    required_columns = [
        "time",
        "open",
        "high",
        "low",
        "close"
    ]

    missing_columns = [
        col for col in required_columns
        if col not in data.columns
    ]

    if missing_columns:

        return {
            "status": "POOR",
            "score": 0,
            "issues": [
                f"Missing columns: {missing_columns}"
            ],
            "warnings": [],
            "checks": {}
        }

    # ------------------------------------------------------
    # 1. TIMESTAMP VALIDATION
    # ------------------------------------------------------

    data["time"] = pd.to_datetime(
        data["time"],
        errors="coerce"
    )

    invalid_times = int(data["time"].isna().sum())

    checks["invalid_timestamps"] = invalid_times

    if invalid_times > 0:

        issues.append(
            f"{invalid_times} invalid timestamps found."
        )

        score -= 20

    data = data.dropna(subset=["time"])

    if data.empty:

        return {
            "status": "POOR",
            "score": 0,
            "issues": ["No valid timestamps available."],
            "warnings": warnings,
            "checks": checks
        }

    # ------------------------------------------------------
    # 2. OHLC VALIDATION
    # ------------------------------------------------------

    price_columns = [
        "open",
        "high",
        "low",
        "close"
    ]

    for col in price_columns:

        data[col] = pd.to_numeric(
            data[col],
            errors="coerce"
        )

    invalid_prices = int(
        data[price_columns].isna().any(axis=1).sum()
    )

    checks["invalid_price_rows"] = invalid_prices

    if invalid_prices > 0:

        issues.append(
            f"{invalid_prices} candles contain invalid prices."
        )

        score -= 20

    valid = data.dropna(subset=price_columns)

    invalid_ohlc = (
        (valid["high"] < valid["low"]) |
        (valid["high"] < valid["open"]) |
        (valid["high"] < valid["close"]) |
        (valid["low"] > valid["open"]) |
        (valid["low"] > valid["close"]) |
        (valid[price_columns] <= 0).any(axis=1)
    )

    invalid_ohlc_count = int(invalid_ohlc.sum())

    checks["invalid_ohlc_candles"] = invalid_ohlc_count

    if invalid_ohlc_count > 0:

        issues.append(
            f"{invalid_ohlc_count} candles have invalid OHLC values."
        )

        score -= 20

    # ------------------------------------------------------
    # 3. DUPLICATE CANDLES
    # ------------------------------------------------------

    duplicate_count = int(
        data["time"].duplicated().sum()
    )

    checks["duplicate_candles"] = duplicate_count

    if duplicate_count > 0:

        warnings.append(
            f"{duplicate_count} duplicate timestamps found."
        )

        score -= 10

    # ------------------------------------------------------
    # 4. VOLUME VALIDATION
    # ------------------------------------------------------

    if "volume" in data.columns:

        data["volume"] = pd.to_numeric(
            data["volume"],
            errors="coerce"
        )

        zero_volume = int(
            (data["volume"] == 0).sum()
        )

        missing_volume = int(
            data["volume"].isna().sum()
        )

        checks["zero_volume_candles"] = zero_volume

        checks["missing_volume_candles"] = missing_volume

        if missing_volume > 0:

            warnings.append(
                f"{missing_volume} candles have missing volume."
            )

            score -= 5

        if zero_volume > 0:

            warnings.append(
                f"{zero_volume} candles have zero volume."
            )

            score -= 5

    else:

        warnings.append("Volume data unavailable.")

        score -= 5

    # ------------------------------------------------------
    # 5. OPEN INTEREST VALIDATION
    # ------------------------------------------------------

    if "oi" in data.columns:

        data["oi"] = pd.to_numeric(
            data["oi"],
            errors="coerce"
        )

        zero_oi = int(
            (data["oi"] == 0).sum()
        )

        missing_oi = int(
            data["oi"].isna().sum()
        )

        checks["zero_oi_candles"] = zero_oi

        checks["missing_oi_candles"] = missing_oi

        if zero_oi > 0:

            warnings.append(
                f"{zero_oi} candles have zero OI."
            )

        if missing_oi > 0:

            warnings.append(
                f"{missing_oi} candles have missing OI."
            )

    else:

        warnings.append("Open interest data unavailable.")

    # ------------------------------------------------------
    # 6. CANDLE COUNT
    # ------------------------------------------------------

    candle_count = len(data)

    checks["candle_count"] = candle_count

    if candle_count < 20:

        issues.append(
            "Insufficient candles for reliable analysis."
        )

        score -= 20

    elif candle_count < 200:

        warnings.append(
            "Less than 200 candles available. "
            "EMA200 analysis may be unreliable."
        )

        score -= 5

    # ------------------------------------------------------
    # 7. TIMESTAMP GAPS
    # ------------------------------------------------------

    sorted_times = (
        data["time"]
        .drop_duplicates()
        .sort_values()
    )

    gaps = sorted_times.diff().dt.total_seconds() / 60

    unusual_gaps = gaps[
        gaps > expected_interval_minutes * 2
    ]

    gap_count = int(len(unusual_gaps))

    checks["unusual_time_gaps"] = gap_count

    if gap_count > 0:

        warnings.append(
            f"{gap_count} unusual candle gaps detected. "
            "Some may be normal market closures."
        )

    # ------------------------------------------------------
    # 8. DATA FRESHNESS
    # ------------------------------------------------------

    latest_time = data["time"].max()

    now = pd.Timestamp.now(tz=latest_time.tz)

    age_minutes = (
        now - latest_time
    ).total_seconds() / 60

    checks["latest_candle_time"] = str(latest_time)

    checks["data_age_minutes"] = round(
        age_minutes, 2
    )

    if age_minutes < -2:

        warnings.append(
            "Latest candle timestamp is in the future."
        )

        score -= 10

    elif age_minutes > max_age_minutes:

        warnings.append(
            "Market data appears stale."
        )

        score -= 15

    # ------------------------------------------------------
    # 9. FINAL QUALITY STATUS
    # ------------------------------------------------------

    score = max(0, min(100, score))

    if score >= 85 and not issues:

        status = "GOOD"

    elif score >= 60 and not issues:

        status = "WARNING"

    else:

        status = "POOR"

    return {

        "status": status,

        "score": score,

        "issues": issues,

        "warnings": warnings,

        "checks": checks

    }


# ==========================================================
# SIMPLE DATA QUALITY SUMMARY
# ==========================================================

def get_data_quality_summary(report):

    if not report:

        return "DATA QUALITY UNAVAILABLE"

    status = report.get(
        "status",
        "UNKNOWN"
    )

    score = report.get(
        "score",
        0
    )

    return (
        f"DATA QUALITY: {status} "
        f"| SCORE: {score}/100"
    )
