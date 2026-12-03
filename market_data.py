import requests
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from urllib.parse import quote


IST = ZoneInfo("Asia/Kolkata")

INDEX_KEYS = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}


def fetch_candle_data(
    token,
    instrument_key,
    interval=5,
    lookback_days=25
):
    """
    Fetch historical and current-day candles from Upstox V3.
    Returns a chronological DataFrame.
    """

    if not token:
        raise ValueError("Upstox access token is missing.")

    if interval < 1 or interval > 300:
        raise ValueError("Interval must be between 1 and 300 minutes.")

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    encoded_key = quote(instrument_key, safe="")

    today = datetime.now(IST).date()
    from_date = today - timedelta(days=lookback_days)

    historical_url = (
        f"https://api.upstox.com/v3/historical-candle/"
        f"{encoded_key}/minutes/{interval}/"
        f"{today.isoformat()}/{from_date.isoformat()}"
    )

    intraday_url = (
        f"https://api.upstox.com/v3/historical-candle/"
        f"intraday/{encoded_key}/minutes/{interval}"
    )

    all_candles = []
    errors = []

    # 1. Fetch historical candles
    try:
        response = requests.get(
            historical_url,
            headers=headers,
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        if result.get("status") == "success":
            all_candles.extend(
                result.get("data", {}).get("candles", [])
            )
        else:
            errors.append("Historical: " + str(result))

    except requests.RequestException as exc:
        errors.append(f"Historical request failed: {exc}")

    # 2. Fetch current-day candles
    try:
        response = requests.get(
            intraday_url,
            headers=headers,
            timeout=30
        )

        response.raise_for_status()

        result = response.json()

        if result.get("status") == "success":
            all_candles.extend(
                result.get("data", {}).get("candles", [])
            )
        else:
            errors.append("Intraday: " + str(result))

    except requests.RequestException as exc:
        errors.append(f"Intraday request failed: {exc}")

    if not all_candles:
        raise RuntimeError(
            "No candle data received. "
            + " | ".join(errors)
        )

    # 3. Convert API response into DataFrame
    df = pd.DataFrame(
        all_candles,
        columns=[
            "time",
            "open",
            "high",
            "low",
            "close",
            "volume",
            "oi"
        ]
    )

    # 4. Convert timestamps to Indian Standard Time
    df["time"] = (
        pd.to_datetime(df["time"], utc=True)
        .dt.tz_convert(IST)
    )

    # 5. Convert numerical columns
    numeric_columns = [
        "open",
        "high",
        "low",
        "close",
        "volume",
        "oi"
    ]

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    # 6. Remove invalid records
    df = df.dropna(
        subset=["time", "open", "high", "low", "close"]
    )

    # 7. Remove duplicate candles
    df = df.drop_duplicates(
        subset=["time"],
        keep="last"
    )

    # 8. Sort oldest to newest
    df = df.sort_values("time").reset_index(drop=True)

    if df.empty:
        raise RuntimeError("No valid candles available.")

    return df


def fetch_index_candles(
    token,
    index_name,
    interval=5,
    lookback_days=25
):
    """
    Fetch candles for NIFTY 50 or BANK NIFTY.
    """

    if index_name not in INDEX_KEYS:
        raise ValueError(
            "Select NIFTY 50 or BANK NIFTY."
        )

    instrument_key = INDEX_KEYS[index_name]

    return fetch_candle_data(
        token=token,
        instrument_key=instrument_key,
        interval=interval,
        lookback_days=lookback_days
    )
