import requests
import pandas as pd

from datetime import datetime
from zoneinfo import ZoneInfo


IST = ZoneInfo("Asia/Kolkata")

OPTION_CONTRACT_URL = (
    "https://api.upstox.com/v2/option/contract"
)

OPTION_CHAIN_URL = (
    "https://api.upstox.com/v2/option/chain"
)

INDEX_KEYS = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}


def get_headers(token):

    if not token:
        raise ValueError("Upstox access token is missing.")

    return {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }


def _parse_expiry_date(value):
    """Parse Upstox expiry values supplied as ISO dates or epoch milliseconds."""
    if value is None or value == "":
        return None
    try:
        if isinstance(value, (int, float)) or str(value).strip().isdigit():
            parsed = pd.to_datetime(int(value), unit="ms", utc=True, errors="coerce")
        else:
            parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return None
        return parsed.date()
    except (TypeError, ValueError, OverflowError):
        return None


def fetch_option_expiries(token, index_name):

    if index_name not in INDEX_KEYS:
        raise ValueError("Invalid index selected.")

    response = requests.get(
        OPTION_CONTRACT_URL,
        headers=get_headers(token),
        params={
            "instrument_key": INDEX_KEYS[index_name]
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if result.get("status") != "success":
        raise RuntimeError("Unable to fetch option contracts.")

    contracts = result.get("data", [])

    today = datetime.now(IST).date()

    expiries = set()

    for contract in contracts:

        expiry_date = _parse_expiry_date(contract.get("expiry"))
        if expiry_date is not None and expiry_date >= today:
            expiries.add(expiry_date)

    if not expiries:
        raise RuntimeError("No valid option expiry found.")

    return sorted(expiries)
def fetch_option_lot_size(token, index_name, expiry_date):
    """
    Fetch the verified lot size for the selected index and expiry.
    Fail closed if contracts are missing or lot sizes conflict.
    """

    if index_name not in INDEX_KEYS:
        raise ValueError("Invalid index selected.")

    response = requests.get(
        OPTION_CONTRACT_URL,
        headers=get_headers(token),
        params={
            "instrument_key": INDEX_KEYS[index_name]
        },
        timeout=30
    )

    response.raise_for_status()
    result = response.json()

    if result.get("status") != "success":
        raise RuntimeError("Unable to fetch option contract lot size.")

    requested_expiry = _parse_expiry_date(expiry_date)
    if requested_expiry is None:
        raise ValueError("Invalid option expiry date.")

    lot_sizes = set()

    for contract in result.get("data", []):
        contract_expiry = _parse_expiry_date(
            contract.get("expiry")
        )

        if contract_expiry != requested_expiry:
            continue

        try:
            lot_size = int(contract.get("lot_size"))
        except (TypeError, ValueError):
            continue

        if lot_size > 0:
            lot_sizes.add(lot_size)

    if not lot_sizes:
        raise RuntimeError(
            "Verified lot size unavailable for selected expiry."
        )

    if len(lot_sizes) != 1:
        raise RuntimeError(
            "Conflicting contract lot sizes found."
            "Paper-trade risk approval is blocked."
        )

    return lot_sizes.pop()

def fetch_option_chain(token, index_name, expiry_date):

    if index_name not in INDEX_KEYS:
        raise ValueError("Invalid index selected.")

    expiry_date = str(expiry_date)

    response = requests.get(
        OPTION_CHAIN_URL,
        headers=get_headers(token),
        params={
            "instrument_key": INDEX_KEYS[index_name],
            "expiry_date": expiry_date
        },
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    if result.get("status") != "success":
        raise RuntimeError("Unable to fetch option chain.")

    rows = result.get("data", [])

    if not rows:
        raise RuntimeError("Option chain is empty.")

    return rows


def safe_number(value):

    try:
        number = float(value)

        if pd.isna(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


def get_option_side(option_data):

    if not option_data:
        return {}

    market = option_data.get("market_data") or {}

    greeks = option_data.get("option_greeks") or {}

    return {
        "instrument_key": option_data.get("instrument_key"),

        "ltp": safe_number(market.get("ltp")),

        "close_price": safe_number(
            market.get("close_price")
        ),

        "volume": safe_number(market.get("volume")),

        "oi": safe_number(market.get("oi")),

        "prev_oi": safe_number(market.get("prev_oi")),

        "bid_price": safe_number(market.get("bid_price")),

        "ask_price": safe_number(market.get("ask_price")),

        "delta": safe_number(greeks.get("delta")),

        "gamma": safe_number(greeks.get("gamma")),

        "theta": safe_number(greeks.get("theta")),

        "vega": safe_number(greeks.get("vega")),

        "iv": safe_number(greeks.get("iv")),

        "pop": safe_number(greeks.get("pop"))
    }


def analyse_option_chain(rows):

    records = []

    for row in rows:

        call = get_option_side(
            row.get("call_options")
        )

        put = get_option_side(
            row.get("put_options")
        )

        call_oi = call.get("oi")
        put_oi = put.get("oi")

        call_prev = call.get("prev_oi")
        put_prev = put.get("prev_oi")

        call_change = (
            call_oi - call_prev
            if call_oi is not None and call_prev is not None
            else None
        )

        put_change = (
            put_oi - put_prev
            if put_oi is not None and put_prev is not None
            else None
        )

        records.append({

            "strike": safe_number(
                row.get("strike_price")
            ),

            "spot": safe_number(
                row.get("underlying_spot_price")
            ),

            "expiry": row.get("expiry"),
            "CE_Instrument_Key": call.get("instrument_key"),
            "PE_Instrument_Key": put.get("instrument_key"),

            "PCR": safe_number(row.get("pcr")),

            "CE_LTP": call.get("ltp"),

            "PE_LTP": put.get("ltp"),

            "CE_OI": call_oi,

            "PE_OI": put_oi,

            "CE_Prev_OI": call_prev,

            "PE_Prev_OI": put_prev,

            "CE_Change_OI": call_change,

            "PE_Change_OI": put_change,

            "CE_Volume": call.get("volume"),

            "PE_Volume": put.get("volume"),

            "CE_IV": call.get("iv"),

            "PE_IV": put.get("iv"),

            "CE_Delta": call.get("delta"),

            "PE_Delta": put.get("delta"),

            "CE_Gamma": call.get("gamma"),

            "PE_Gamma": put.get("gamma"),

            "CE_Theta": call.get("theta"),

            "PE_Theta": put.get("theta"),

            "CE_Vega": call.get("vega"),

            "PE_Vega": put.get("vega"),

            "CE_POP": call.get("pop"),

            "PE_POP": put.get("pop"),

            "CE_Bid": call.get("bid_price"),

            "CE_Ask": call.get("ask_price"),

            "PE_Bid": put.get("bid_price"),

            "PE_Ask": put.get("ask_price")

        })

    df = pd.DataFrame(records)

    df = df.dropna(subset=["strike"])

    df = df.sort_values("strike").reset_index(drop=True)

    if df.empty:
        raise RuntimeError("No valid option strikes found.")

    return df


def calculate_option_intelligence(df):

    if df is None or df.empty:
        raise ValueError("Option chain data is empty.")

    df = df.copy()

    ce_oi_values = pd.to_numeric(df["CE_OI"], errors="coerce")
    pe_oi_values = pd.to_numeric(df["PE_OI"], errors="coerce")
    # Negative OI is invalid; missing OI must not be silently treated as zero.
    ce_oi_values = ce_oi_values.where(ce_oi_values >= 0)
    pe_oi_values = pe_oi_values.where(pe_oi_values >= 0)
    ce_oi_complete = bool(ce_oi_values.notna().all())
    pe_oi_complete = bool(pe_oi_values.notna().all())
    total_ce_oi = ce_oi_values.sum(min_count=len(df))
    total_pe_oi = pe_oi_values.sum(min_count=len(df))

    if (
        ce_oi_complete and pe_oi_complete
        and pd.notna(total_ce_oi) and total_ce_oi > 0
    ):
        aggregate_pcr = float(total_pe_oi / total_ce_oi)
    else:
        aggregate_pcr = None

    # A zero or entirely missing OI column is not evidence of a level.
    ce_oi = ce_oi_values
    pe_oi = pe_oi_values

    ce_valid = df.loc[ce_oi.notna() & (ce_oi > 0), ["strike"]].copy()
    pe_valid = df.loc[pe_oi.notna() & (pe_oi > 0), ["strike"]].copy()
    ce_valid["oi"] = ce_oi.loc[ce_valid.index]
    pe_valid["oi"] = pe_oi.loc[pe_valid.index]

    resistance = (
        float(ce_valid.loc[ce_valid["oi"].idxmax(), "strike"])
        if not ce_valid.empty else None
    )
    support = (
        float(pe_valid.loc[pe_valid["oi"].idxmax(), "strike"])
        if not pe_valid.empty else None
    )

    # Maximum Pain calculation
    strikes = df["strike"].tolist()

    max_pain = None

    if (
        ce_oi_complete and pe_oi_complete
        and pd.notna(total_ce_oi) and pd.notna(total_pe_oi)
        and (total_ce_oi + total_pe_oi) > 0
    ):

        payout_values = []

        for settlement in strikes:

            call_payout = (
                ce_oi_values.fillna(0)
                * (settlement - df["strike"]).clip(lower=0)
            ).sum()

            put_payout = (
                pe_oi_values.fillna(0)
                * (df["strike"] - settlement).clip(lower=0)
            ).sum()

            payout_values.append(
                call_payout + put_payout
            )

        max_pain = strikes[
            payout_values.index(min(payout_values))
        ]

    return {

        "total_ce_oi": float(total_ce_oi) if pd.notna(total_ce_oi) else None,

        "total_pe_oi": float(total_pe_oi) if pd.notna(total_pe_oi) else None,

        "ce_oi_complete": ce_oi_complete,

        "pe_oi_complete": pe_oi_complete,

        "aggregate_pcr": aggregate_pcr,

        "potential_support": support,

        "potential_resistance": resistance,

        "max_pain": (
            float(max_pain)
            if max_pain is not None
            else None
        )

    }


def fetch_complete_option_analysis(
    token,
    index_name,
    expiry_date
):

    rows = fetch_option_chain(
        token,
        index_name,
        expiry_date
    )

    df = analyse_option_chain(rows)

    intelligence = calculate_option_intelligence(df)

    return {
        "index_name": index_name,
        "expiry": str(expiry_date),
        "option_chain": df,
        "intelligence": intelligence
    }
