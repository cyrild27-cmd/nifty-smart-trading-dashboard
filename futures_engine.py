import requests
import pandas as pd

from datetime import datetime
from zoneinfo import ZoneInfo

from market_data import fetch_candle_data
from timestamp_utils import to_ist_series

IST = ZoneInfo("Asia/Kolkata")

FUTURES_SEARCH_URL = (
    "https://api.upstox.com/v2/instruments/search"
)


INDEX_SEARCH = {
    "NIFTY 50": ("NIFTY", "NSE"),
    "BANK NIFTY": ("BANKNIFTY", "NSE"),
    "SENSEX": ("SENSEX", "BSE"),
    "NIFTY FINANCIAL SERVICES": ("FINNIFTY", "NSE"),
    "NIFTY MIDCAP SELECT": ("MIDCPNIFTY", "NSE"),
}


def find_nearest_futures_contract(token, index_name, *, underlying_symbol=None, exchange=None):

    """
    Find the nearest unexpired contract for the supplied verified exchange and symbol.
    """

    if underlying_symbol is None or exchange is None:
        if index_name not in INDEX_SEARCH:
            raise ValueError("No verified futures mapping is configured for this index.")
        underlying_symbol, exchange = INDEX_SEARCH[index_name]

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    params = {
        "query": underlying_symbol,
        "exchanges": exchange,
        "segments": "FO",
        "instrument_types": "FUT",
        "page_number": 1,
        "records": 30
    }

    response = requests.get(
        FUTURES_SEARCH_URL,
        headers=headers,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if result.get("status") != "success":
        raise RuntimeError("Futures contract search failed.")

    contracts = result.get("data", [])

    today = datetime.now(IST).date()

    valid_contracts = []

    for contract in contracts:

        if contract.get("instrument_type") != "FUT":
            continue

        underlying = str(
            contract.get("underlying_symbol", "")
        ).upper()

        expected = underlying_symbol

        if underlying != expected:
            continue

        expiry_value = contract.get("expiry")

        if not expiry_value:
            continue

        # Upstox instrument masters may encode expiry as Unix milliseconds.
        # Parsing a millisecond epoch as pandas' default nanoseconds silently
        # produces a date in 1970 and can corrupt nearest-contract selection.
        try:
            if isinstance(expiry_value, (int, float)) or str(expiry_value).isdigit():
                expiry_date = pd.to_datetime(
                    int(expiry_value), unit="ms", utc=True, errors="coerce"
                ).date()
            else:
                parsed_expiry = pd.to_datetime(expiry_value, errors="coerce")
                expiry_date = None if pd.isna(parsed_expiry) else parsed_expiry.date()
        except (TypeError, ValueError, OverflowError):
            expiry_date = None

        if expiry_date is None or expiry_date < today:
            continue

        if not contract.get("instrument_key"):
            continue

        contract["expiry_date"] = expiry_date

        valid_contracts.append(contract)

    if not valid_contracts:
        raise RuntimeError(
            f"No valid {index_name} futures contract found."
        )

    # Select nearest unexpired contract
    valid_contracts.sort(
        key=lambda x: x["expiry_date"]
    )

    return valid_contracts[0]


def classify_futures_position(
    price_change,
    oi_change
):

    """
    Classify futures positioning using price and OI changes.
    """

    if pd.isna(oi_change) or pd.isna(price_change):
        return "OI DATA UNAVAILABLE"

    if oi_change > 0 and price_change > 0:
        return "LONG BUILD-UP"

    elif oi_change > 0 and price_change < 0:
        return "SHORT BUILD-UP"

    elif oi_change < 0 and price_change > 0:
        return "SHORT COVERING"

    elif oi_change < 0 and price_change < 0:
        return "LONG UNWINDING"

    return "NEUTRAL"


def analyse_futures_candles(df):

    """
    Calculate futures price, VWAP, volume and OI intelligence.
    """

    if df is None or df.empty:
        raise ValueError("No futures candle data available.")

    df = df.copy()

    required = [
        "time",
        "high",
        "low",
        "close",
        "volume",
        "oi"
    ]

    for col in required:
        if col not in df.columns:
            raise ValueError(
                f"Missing futures column: {col}"
            )

    # Normalize exchange timestamps consistently.
    # Naive timestamps are interpreted as IST; aware timestamps are converted to IST.
    df["time"] = to_ist_series(df["time"], index=df.index)

    for col in [
        "high",
        "low",
        "close",
        "volume",
        "oi"
    ]:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df.dropna(
        subset=["time", "high", "low", "close"]
    )

    df = df.sort_values("time").reset_index(drop=True)

    if len(df) < 2:
        raise ValueError(
            "At least two futures candles are required."
        )

    latest = df.iloc[-1]
    previous = df.iloc[-2]

    # Price change between the latest and previous available futures candles.
    price_change = latest["close"] - previous["close"]
    if pd.notna(previous["close"]) and previous["close"] != 0:
        price_change_percent = (price_change / previous["close"]) * 100
    else:
        price_change_percent = None

    # Open Interest change
    latest_oi = latest["oi"]
    previous_oi = previous["oi"]

    if (
        pd.notna(latest_oi)
        and pd.notna(previous_oi)
        and latest_oi > 0
        and previous_oi > 0
    ):
        oi_change = latest_oi - previous_oi

        oi_change_percent = (
            oi_change / previous_oi
        ) * 100

    else:
        oi_change = None
        oi_change_percent = None

    # Volume
    latest_volume = latest["volume"]
    if pd.isna(latest_volume):
        latest_volume = None
    else:
        latest_volume = float(latest_volume)

    # VWAP calculation for latest trading session
    df["trading_date"] = df["time"].dt.date

    latest_date = df["trading_date"].iloc[-1]

    session = df[
        df["trading_date"] == latest_date
    ].copy()

    session["volume"] = pd.to_numeric(session["volume"], errors="coerce")

    typical_price = (
        session["high"]
        + session["low"]
        + session["close"]
    ) / 3

    # Missing volume must not be silently converted to zero: that would
    # understate traded volume and produce a misleading VWAP.
    if session["volume"].isna().any() or (session["volume"] < 0).any():
        vwap = None
    else:
        total_volume = session["volume"].sum()
        if total_volume > 0:
            vwap = float((typical_price * session["volume"]).sum() / total_volume)
        else:
            vwap = None

    # Position classification
    market_signal = classify_futures_position(
        price_change,
        oi_change
    )

    # Price versus VWAP
    if vwap is None:
        vwap_position = "VWAP UNAVAILABLE"

    elif latest["close"] > vwap:
        vwap_position = "ABOVE VWAP"

    elif latest["close"] < vwap:
        vwap_position = "BELOW VWAP"

    else:
        vwap_position = "AT VWAP"

    return {
        "price": float(latest["close"]),
        "price_change": float(price_change),
        "price_change_percent": (
            float(price_change_percent)
            if price_change_percent is not None and pd.notna(price_change_percent)
            else None
        ),
        "volume": float(latest_volume) if latest_volume is not None else None,
        "oi": (
            float(latest_oi)
            if pd.notna(latest_oi)
            else None
        ),
        "oi_change": oi_change,
        "oi_change_percent": oi_change_percent,
        "vwap": vwap,
        "vwap_position": vwap_position,
        "market_signal": market_signal,
        "latest_time": latest["time"],
        "session_date": latest_date,
        "candles": df
    }


def fetch_futures_analysis(
    token,
    index_name,
    interval=5,
    lookback_days=25,
    *,
    underlying_symbol=None,
    exchange=None
):

    """
    Complete futures analysis for NIFTY or BANK NIFTY.
    """

    if not token:
        raise ValueError(
            "Please enter your Upstox access token."
        )

    # 1. Find nearest valid futures contract
    contract = find_nearest_futures_contract(
        token,
        index_name,
        underlying_symbol=underlying_symbol,
        exchange=exchange
    )

    instrument_key = contract["instrument_key"]

    # 2. Fetch futures candles
    candles = fetch_candle_data(
        token=token,
        instrument_key=instrument_key,
        interval=interval,
        lookback_days=lookback_days
    )

    # 3. Analyse futures data
    analysis = analyse_futures_candles(candles)

    # 4. Add contract details
    analysis["index_name"] = index_name

    analysis["trading_symbol"] = (
        contract.get("trading_symbol", "Unavailable")
    )

    analysis["instrument_key"] = instrument_key

    analysis["expiry"] = contract["expiry_date"]

    analysis["lot_size"] = contract.get("lot_size")

    return analysis
