import streamlit as st
import pandas as pd, numpy as np, requests
from datetime import date
import streamlit.components.v1 as components
from streamlit_autorefresh import st_autorefresh
st.set_page_config(page_title="NIFTY Smart Trading Dashboard",layout="wide")
st.title("NIFTY SMART TRADING DASHBOARD")
st.caption("Read-only decision support MVP • No order placement • Verify prices in Upstox")
with st.sidebar:
    st.header("Upstox")
    token=st.text_input("Access token",type="password",help="Enter locally only. Never share it.")
    expiry=st.date_input("Option expiry",value=date.today())
    st.header("Risk controls")
    risk_limit=st.number_input("Maximum loss allowed (₹)",min_value=100,value=7500,step=100)
    entry=st.number_input("Option entry premium (₹)",min_value=0.0,value=0.0,step=0.05)
    qty=st.number_input("Total quantity",min_value=1,value=65)
    stop=st.number_input("Planned stop premium (₹)",min_value=0.0,value=0.0,step=0.05)
    target=st.number_input("Planned target premium (₹)",min_value=0.0,value=0.0,step=0.05)
st.subheader("1. Upstox NIFTY / BANK NIFTY Chart")
st.caption("5-minute candles fetched directly from Upstox.")
st.subheader("2. Automatic Upstox Indicator Analysis")

candle_index = st.selectbox(
    "Select Index for Technical Analysis",
    ["NIFTY 50", "BANK NIFTY"]
)

candle_key = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}[candle_index]
st_autorefresh(
    interval=60 * 1000,
    key="upstox_auto_refresh"
)
if st.button("Fetch 5-Minute Candle Data") or token:
    if not token:
        st.error("Please enter your Upstox access token in the sidebar.")

    else:
        try:
            encoded_key = candle_key.replace("|", "%7C").replace(" ", "%20")

            today_ist = pd.Timestamp.now(
                tz="Asia/Kolkata"
            ).date()

            to_date = today_ist.isoformat()

            from_date = (
                today_ist - pd.Timedelta(days=25)
            ).isoformat()

            headers = {
                "Accept": "application/json",
                "Authorization": f"Bearer {token}"
            }

            # 1. FETCH HISTORICAL CANDLES

            historical_url = (
                f"https://api.upstox.com/v3/historical-candle/"
                f"{encoded_key}/minutes/5/{to_date}/{from_date}"
            )

            historical_response = requests.get(
                historical_url,
                headers=headers,
                timeout=30
            )

            historical_response.raise_for_status()

            historical_candles = (
                historical_response.json()
                .get("data", {})
                .get("candles", [])
            )

            # 2. FETCH TODAY'S INTRADAY CANDLES

            intraday_url = (
                f"https://api.upstox.com/v3/historical-candle/"
                f"intraday/{encoded_key}/minutes/5"
            )

            intraday_response = requests.get(
                intraday_url,
                headers=headers,
                timeout=30
            )

            intraday_response.raise_for_status()

            intraday_candles = (
                intraday_response.json()
                .get("data", {})
                .get("candles", [])
            )

            # 3. COMBINE BOTH DATASETS

            candles = historical_candles + intraday_candles

            if intraday_candles:
                st.success(
                    f"Today's intraday candles received: "
                    f"{len(intraday_candles)}"
                )
            else:
                st.warning(
                    "No current-day intraday candles received from Upstox."
                )

            if not candles:
                st.warning("No candle data returned by Upstox.")
            else:
                d = pd.DataFrame(
                    candles,
                    columns=[
                        "time", "open", "high", "low",
                        "close", "volume", "oi"
                    ]
                )

                d["time"] = pd.to_datetime(
                  d["time"], utc=True
                ).dt.tz_convert("Asia/Kolkata")

                d = d.drop_duplicates(
                    subset=["time"],
                    keep="last"
                )

                d = d.sort_values(
                    "time"
                ).reset_index(drop=True)

                for col in ["open", "high", "low", "close", "volume"]:
                    d[col] = pd.to_numeric(d[col], errors="coerce")

                d = d.dropna(
                    subset=["open", "high", "low", "close", "volume"]
                )

                d["ema9"] = d.close.ewm(span=9, adjust=False).mean()
                d["ema20"] = d.close.ewm(span=20, adjust=False).mean()
                d["ema50"] = d.close.ewm(span=50, adjust=False).mean()

                delta = d.close.diff()
                gain = delta.clip(lower=0).ewm(
                    alpha=1/14, adjust=False
                ).mean()

                loss = (-delta.clip(upper=0)).ewm(
                    alpha=1/14, adjust=False
                ).mean()

                d["rsi14"] = 100 - (
                    100 / (1 + gain / loss.replace(0, float("nan")))
                )

                tp = (d.high + d.low + d.close) / 3

                session = d["time"].dt.date

                cumulative_pv = (tp * d.volume).groupby(session).cumsum()
                cumulative_vol = d.volume.groupby(session).cumsum()

                d["vwap"] = cumulative_pv / cumulative_vol.replace(
                    0, float("nan")
                )

                m = (
                    d.close.ewm(span=12, adjust=False).mean()
                    - d.close.ewm(span=26, adjust=False).mean()
                )

                d["macd"] = m
                d["macd_signal"] = m.ewm(
                    span=9, adjust=False
                ).mean()

                x = d.iloc[-1]

                bull = sum([
                    x.close > x.vwap,
                    x.ema9 > x.ema20,
                    x.ema20 > x.ema50,
                    x.rsi14 > 55,
                    x.macd > x.macd_signal
                ])

                bear = sum([
                    x.close < x.vwap,
                    x.ema9 < x.ema20,
                    x.ema20 < x.ema50,
                    x.rsi14 < 45,
                    x.macd < x.macd_signal
                ])

                st.success(
                  f"{candle_index}: {len(d)} candles loaded successfully."
                )
                st.info(
                  f"Latest available candle: "
                  f"{x['time'].strftime('%d-%b-%Y | %I:%M %p')} IST"
                )

                a, b, c, e = st.columns(4)

                a.metric("Latest Close", f"{x.close:,.2f}")
                b.metric("VWAP", f"{x.vwap:,.2f}")
                c.metric("RSI 14", f"{x.rsi14:.1f}")
                e.metric("MACD", f"{x.macd:.2f}")

                st.write(
                    f"Bullish checklist: {bull}/5 | "
                    f"Bearish checklist: {bear}/5"
                )

                if bull >= 4:
                    st.success("Bullish conditions aligned — not a buy instruction.")
                elif bear >= 4:
                    st.error("Bearish conditions aligned — not a sell instruction.")
                else:
                    st.warning("Mixed conditions: WAIT for confirmation.")

                st.subheader("EMA and VWAP Chart")

                st.line_chart(
                    d.set_index("time")[
                        ["close", "ema9", "ema20", "ema50", "vwap"]
                    ]
                )

                st.subheader("Latest Candle Data")

                st.dataframe(
                    d.tail(15),
                    use_container_width=True
                )

        except Exception as ex:
            st.error(f"Unable to fetch candle data: {ex}")

token = st.text_input(
    "Enter Upstox Access Token",
    type="password"
)
st.subheader("3. NIFTY / BANK NIFTY Futures Analysis")

if st.button("Fetch BOTH NIFTY and BANK NIFTY Futures"):

    if not token:
        st.error("Please enter your Upstox access token.")

    else:
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {token}"
        }

        results = []

        for index_name in ["NIFTY", "BANKNIFTY"]:

            try:
                st.write(f"Fetching {index_name} futures...")

                search_url = "https://api.upstox.com/v2/instruments/search"

                params = {
                    "query": index_name,
                    "exchanges": "NSE",
                    "segments": "FO",
                    "instrument_types": "FUT",
                    "page_number": 1,
                    "records": 30
                }

                response = requests.get(
                    search_url,
                    params=params,
                    headers=headers,
                    timeout=20
                )

                response.raise_for_status()

                contracts = response.json().get("data", [])

                today = date.today().isoformat()

                contracts = [
                    item for item in contracts
                    if item.get("instrument_type") == "FUT"
                    and item.get("expiry", "") >= today
                    and item.get("trading_symbol", "").upper().startswith(index_name)
                ]

                if not contracts:
                    st.warning(f"No active {index_name} futures found.")
                    continue

                contracts.sort(key=lambda item: item["expiry"])

                future = contracts[0]

                future_key = future["instrument_key"]

                encoded_key = future_key.replace("|", "%7C")

                to_date = date.today().isoformat()

                from_date = (
                    date.today() - pd.Timedelta(days=25)
                ).isoformat()

                candle_url = (
                    f"https://api.upstox.com/v3/historical-candle/"
                    f"{encoded_key}/minutes/5/{to_date}/{from_date}"
                )

                r = requests.get(
                    candle_url,
                    headers=headers,
                    timeout=30
                )

                r.raise_for_status()

                candles = (
                    r.json().get("data", {}).get("candles", [])
                )

                if not candles:
                    st.warning(f"No {index_name} futures candles.")
                    continue

                fd = pd.DataFrame(
                    candles,
                    columns=[
                        "time", "open", "high", "low",
                        "close", "volume", "oi"
                    ]
                )

                fd["time"] = pd.to_datetime(fd["time"])

                fd = fd.sort_values("time").reset_index(drop=True)

                for col in ["high", "low", "close", "volume"]:
                    fd[col] = pd.to_numeric(
                        fd[col], errors="coerce"
                    )

                fd = fd.dropna(
                    subset=["high", "low", "close", "volume"]
                )

                typical_price = (
                    fd["high"] + fd["low"] + fd["close"]
                ) / 3

                session = fd["time"].dt.date

                pv = (
                    typical_price * fd["volume"]
                ).groupby(session).cumsum()

                vol = (
                    fd["volume"]
                ).groupby(session).cumsum()

                fd["vwap"] = pv / vol.replace(0, float("nan"))
                fd["oi"] = pd.to_numeric(fd["oi"], errors="coerce")

                latest = fd.iloc[-1]

                previous_price = (
                    fd.iloc[-2]["close"]
                    if len(fd) >= 2
                    else None
                )

                previous_oi = (
                    fd.iloc[-2]["oi"]
                    if len(fd) >= 2 and pd.notna(fd.iloc[-2]["oi"])
                    else None
                )

                current_oi = (
                    latest["oi"]
                    if pd.notna(latest["oi"])
                    else None
                )

                oi_change = (
                    current_oi - previous_oi
                    if current_oi is not None
                    and previous_oi is not None
                    else None
                )

                price_change = (
                    latest["close"] - previous_price
                    if previous_price is not None
                    else 0
                )

                if oi_change is None:
                    market_signal = "OI DATA UNAVAILABLE"
                    signal_color = "info"

                elif oi_change > 0 and price_change > 0:
                    market_signal = "LONG BUILD-UP"
                    signal_color = "success"

                elif oi_change > 0 and price_change < 0:
                    market_signal = "SHORT BUILD-UP"
                    signal_color = "error"

                elif oi_change < 0 and price_change > 0:
                    market_signal = "SHORT COVERING"
                    signal_color = "success"

                elif oi_change < 0 and price_change < 0:
                    market_signal = "LONG UNWINDING"
                    signal_color = "warning"

                else:
                    market_signal = "NO CLEAR SIGNAL"
                    signal_color = "info"

                oi_change_pct = (
                    (oi_change / previous_oi) * 100
                    if oi_change is not None
                    and previous_oi is not None
                    and previous_oi > 0
                    else None
                )

                results.append({
                    "index": index_name,
                    "contract": future["trading_symbol"],
                    "price": latest["close"],
                    "price_change": price_change,
                    "market_signal": market_signal,
                    "signal_color": signal_color,
                    "vwap": latest["vwap"],
                    "volume": latest["volume"],
                    "oi": current_oi,
                    "oi_change": oi_change,
                    "oi_change_pct": oi_change_pct,
                    "data": fd
                })

            except Exception as ex:
                st.error(f"{index_name} error: {ex}")

            st.subheader("Combined Futures Comparison")

            columns = st.columns(1)

            for i, result in enumerate(results):

                with columns[0]:

                    st.markdown(f"### {result['index']}")

            st.subheader("Combined Futures Comparison")

            columns = st.columns(1)

            for i, result in enumerate(results):

                with columns[0]:

                    st.markdown(f"### {result['index']}")

                    st.info(f"Contract: {result['contract']}")

                    st.metric(
                        "Futures Price",
                        f"{result['price']:,.2f}"
                    )

                    st.metric(
                        "Futures VWAP",
                        f"{result['vwap']:,.2f}"
                        if pd.notna(result["vwap"])
                        else "Unavailable"
                    )

                    st.metric(
                        "Latest Volume",
                        f"{result['volume']:,.0f}"
                    )
                    
                    st.metric(
                        "Open Interest",
                        f"{result['oi']:,.0f}"
                        if result["oi"] is not None
                        else "Unavailable"
                    )

                    st.metric(
                        "Change in OI",
                        f"{result['oi_change']:+,.0f}"
                        if result["oi_change"] is not None
                        else "Unavailable"
                    )

                    st.metric(
                        "Change in OI (%)",
                        f"{result['oi_change_pct']:+.2f}%"
                        if result["oi_change_pct"] is not None
                        else "Unavailable"
                    )
                    st.markdown("#### Futures Market Interpretation")
                    st.caption(
                        "Based on price and OI changes between consecutive "
                        "5-minute candles. These are indicative signals only."
                    )

                    if result["signal_color"] == "success":
                        st.success(result["market_signal"])

                    elif result["signal_color"] == "error":
                        st.error(result["market_signal"])

                    elif result["signal_color"] == "warning":
                        st.warning(result["market_signal"])

                    else:
                        st.info(result["market_signal"])

                    
                    if pd.notna(result["vwap"]):

                        if result["price"] > result["vwap"]:
                            st.success("Trading ABOVE VWAP")
                        elif result["price"] < result["vwap"]:
                            st.error("Trading BELOW VWAP")
                        else:
                            st.warning("Trading AT VWAP")

                        st.line_chart(
                        result["data"].set_index("time")[["close", "vwap"]]
                    )
                    if result["signal_color"] == "success":
                        st.success(result["market_signal"])

                    elif result["signal_color"] == "error":
                        st.error(result["market_signal"])

                    elif result["signal_color"] == "warning":
                        st.warning(result["market_signal"])

                    else:
                        st.info(result["market_signal"])

                    
                    if pd.notna(result["vwap"]):

                        if result["price"] > result["vwap"]:
                            st.success("Trading ABOVE VWAP")
                        elif result["price"] < result["vwap"]:
                            st.error("Trading BELOW VWAP")
                        else:
                            st.warning("Trading AT VWAP")

                    st.line_chart(
                        result["data"].set_index("time")[["close", "vwap"]]
                    )

            st.subheader("Market Comparison")

            if len(results) == 2:

                st.write(
                    "Both futures contracts have been fetched successfully."
                )

                above = sum(
                    1 for item in results
                    if pd.notna(item["vwap"])
                    and item["price"] > item["vwap"]
                )

                below = sum(
                    1 for item in results
                    if pd.notna(item["vwap"])
                    and item["price"] < item["vwap"]
                )

                if above == 2:
                    st.success("Both indices are above futures VWAP.")
                elif below == 2:
                    st.error("Both indices are below futures VWAP.")
                else:
                    st.warning("Mixed futures signals — wait for confirmation.")

                    st.caption(
                    "VWAP position is one indicator, not a trading instruction."
                )

    st.subheader("3. Upstox NIFTY option chain")

index_name = st.selectbox(
    "Select Trading Index",
    ["NIFTY 50", "BANK NIFTY"]
)

instrument_key = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}[index_name]


if token:
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    if st.button("Load NIFTY Expiries"):
        try:
            r = requests.get(
                "https://api.upstox.com/v2/option/contract",
                params={"instrument_key": instrument_key},
                headers=headers,
                timeout=20
            )

            r.raise_for_status()

            contracts = r.json().get("data", [])

            today_ist = pd.Timestamp.now(
                tz="Asia/Kolkata"
            ).date()

            expiry_dates = set()

            for contract in contracts:
                raw_expiry = contract.get("expiry")

                if raw_expiry:
                    parsed_expiry = pd.to_datetime(
                        raw_expiry,
                        errors="coerce"
                    )

                    if pd.notna(parsed_expiry):
                        expiry_date = parsed_expiry.date()

                        if expiry_date >= today_ist:
                            expiry_dates.add(
                                expiry_date.isoformat()
                            )

            expiries = sorted(expiry_dates)

            st.session_state["nifty_expiries"] = expiries

            if expiries:
                st.success(
                    f"{len(expiries)} upcoming expiry dates loaded."
                )
            else:
                st.session_state["nifty_expiries"] = []
                st.warning(
                    "No upcoming expiry dates returned by Upstox."
                )

        except Exception as ex:
            st.error(f"Expiry request failed: {ex}")

if st.session_state.get("nifty_expiries"):

    expiry = st.selectbox(
        "Select NIFTY expiry",
        st.session_state["nifty_expiries"]
    )

    if st.button("Fetch Option Chain", type="primary"):
        try:
            r = requests.get(
                "https://api.upstox.com/v2/option/chain",
                params={
                    "instrument_key": instrument_key,
                    "expiry_date": expiry
                },
                headers=headers,
                timeout=20
            )
            r.raise_for_status()

            rows = []

            for z in r.json().get("data", []):
                ce = z.get("call_options") or {}
                pe = z.get("put_options") or {}
                cm = ce.get("market_data") or {}
                pm = pe.get("market_data") or {}
                cg = ce.get("option_greeks") or {}
                pg = pe.get("option_greeks") or {}

                rows.append({
                    "Strike": z.get("strike_price"),
                    "Spot": z.get("underlying_spot_price"),
                    "CE LTP": cm.get("ltp"),
                    "CE OI": cm.get("oi"),
                    "CE Change OI": (cm.get("oi") or 0) - (cm.get("prev_oi") or 0),
                    "CE IV": cg.get("iv"),
                    "CE Delta": cg.get("delta"),
                    "PE LTP": pm.get("ltp"),
                    "PE OI": pm.get("oi"),
                    "PE Change OI": (pm.get("oi") or 0) - (pm.get("prev_oi") or 0),
                    "PE IV": pg.get("iv"),
                    "PE Delta": pg.get("delta"),
                    "PCR": z.get("pcr")
                })

            if rows:
                df = pd.DataFrame(rows)
                                # OPTION CHAIN INTELLIGENCE

                st.subheader("Option Chain Intelligence")

                numeric_columns = [
                    "Strike",
                    "CE OI",
                    "PE OI",
                    "CE Change OI",
                    "PE Change OI"
                ]

                for col in numeric_columns:
                    df[col] = pd.to_numeric(
                        df[col],
                        errors="coerce"
                    )

                # Highest Call OI - Potential Resistance

                ce_valid = df.dropna(subset=["CE OI"])

                if not ce_valid.empty:
                    max_ce = ce_valid.loc[
                        ce_valid["CE OI"].idxmax()
                    ]

                    resistance = max_ce["Strike"]
                    resistance_oi = max_ce["CE OI"]
                else:
                    resistance = None
                    resistance_oi = 0

                # Highest Put OI - Potential Support

                pe_valid = df.dropna(subset=["PE OI"])

                if not pe_valid.empty:
                    max_pe = pe_valid.loc[
                        pe_valid["PE OI"].idxmax()
                    ]

                    support = max_pe["Strike"]
                    support_oi = max_pe["PE OI"]
                else:
                    support = None
                    support_oi = 0

                # Aggregate PCR

                total_ce_oi = df["CE OI"].sum()
                total_pe_oi = df["PE OI"].sum()

                pcr = (
                    total_pe_oi / total_ce_oi
                    if total_ce_oi > 0
                    else 0
                )

                col1, col2, col3 = st.columns(3)

                with col1:
                    st.metric(
                        "Potential Support",
                        f"{support:,.0f}" if support is not None else "N/A"
                    )

                with col2:
                    st.metric(
                        "Potential Resistance",
                        f"{resistance:,.0f}" if resistance is not None else "N/A"
                    )
                with col3:
                    pass


st.subheader("3. Upstox NIFTY / BANK NIFTY Option Chain")

index_name = st.selectbox(
    "Select Trading Index",
    ["NIFTY 50", "BANK NIFTY"],
    key="option_index_selector"
)

index_name = st.selectbox(
    "Select Trading Index",
    ["NIFTY 50", "BANK NIFTY"],
    key="option_index_selector"
)

instrument_key = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}[index_name]

expiry_state_key = f"expiries_{index_name}"

if token:

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    if st.button(f"Load {index_name} Expiries"):

        try:
            r = requests.get(
                "https://api.upstox.com/v2/option/contract",
                params={"instrument_key": instrument_key},
                headers=headers,
                timeout=20
            )

            r.raise_for_status()

            contracts = r.json().get("data", [])

            today_ist = pd.Timestamp.now(
                tz="Asia/Kolkata"
            ).date()

            expiry_dates = set()

            for contract in contracts:

                raw_expiry = contract.get("expiry")

                if raw_expiry:

                    parsed_expiry = pd.to_datetime(
                        raw_expiry,
                        errors="coerce"
                    )

                    if pd.notna(parsed_expiry):

                        expiry_date = parsed_expiry.date()

                        if expiry_date >= today_ist:
                            expiry_dates.add(
                                expiry_date.isoformat()
                            )

            expiries = sorted(expiry_dates)

            st.session_state[expiry_state_key] = expiries

            if expiries:
                st.success(
                    f"{len(expiries)} upcoming "
                    f"{index_name} expiries loaded."
                )
            else:
                st.warning(
                    f"No upcoming {index_name} expiries found."
                )

        except Exception as ex:
            st.error(f"Expiry request failed: {ex}")

    expiries = st.session_state.get(
        expiry_state_key, []
    )

    if expiries:

        expiry = st.selectbox(
            f"Select {index_name} Expiry",
            expiries,
            key=f"expiry_selector_{index_name}"
        )

        if st.button(
            f"Fetch {index_name} Option Chain",
            type="primary"
        ):

            try:
                r = requests.get(
                    "https://api.upstox.com/v2/option/chain",
                    params={
                        "instrument_key": instrument_key,
                        "expiry_date": expiry
                    },
                    headers=headers,
                    timeout=20
                )

                r.raise_for_status()

                rows = []

                for z in r.json().get("data", []):

                    ce = z.get("call_options") or {}
                    pe = z.get("put_options") or {}

                    cm = ce.get("market_data") or {}
                    pm = pe.get("market_data") or {}

                    cg = ce.get("option_greeks") or {}
                    pg = pe.get("option_greeks") or {}

                    rows.append({
                        "Strike": z.get("strike_price"),
                        "Spot": z.get("underlying_spot_price"),
                        "CE LTP": cm.get("ltp"),
                        "CE OI": cm.get("oi"),
                        "CE Change OI": (
                            (cm.get("oi") or 0)
                            - (cm.get("prev_oi") or 0)
                        ),
                        "CE IV": cg.get("iv"),
                        "CE Delta": cg.get("delta"),
                        "PE LTP": pm.get("ltp"),
                        "PE OI": pm.get("oi"),
                        "PE Change OI": (
                            (pm.get("oi") or 0)
                            - (pm.get("prev_oi") or 0)
                        ),
                        "PE IV": pg.get("iv"),
                        "PE Delta": pg.get("delta"),
                        "PCR": z.get("pcr")
                    })

                if rows:

                    df = pd.DataFrame(rows)

                    # OPTION CHAIN INTELLIGENCE

                    st.subheader(
                        f"{index_name} Option Chain Intelligence"
                    )

                    numeric_columns = [
                        "Strike",
                        "CE OI",
                        "PE OI",
                        "CE Change OI",
                        "PE Change OI"
                    ]

                    for col in numeric_columns:
                        df[col] = pd.to_numeric(
                            df[col],
                            errors="coerce"
                        )

                    # Potential Resistance

                    ce_valid = df.dropna(
                        subset=["CE OI"]
                    )

                    if not ce_valid.empty:

                        max_ce = ce_valid.loc[
                            ce_valid["CE OI"].idxmax()
                        ]

                        resistance = max_ce["Strike"]

                    else:
                        resistance = None

                    # Potential Support

                    pe_valid = df.dropna(
                        subset=["PE OI"]
                    )

                    if not pe_valid.empty:

                        max_pe = pe_valid.loc[
                            pe_valid["PE OI"].idxmax()
                        ]

                        support = max_pe["Strike"]

                    else:
                        support = None

                    # Aggregate PCR

                    total_ce_oi = df["CE OI"].sum()
                    total_pe_oi = df["PE OI"].sum()

                    pcr = (
                        total_pe_oi / total_ce_oi
                        if total_ce_oi > 0
                        else 0
                    )

                    col1, col2, col3 = st.columns(3)

                    with col1:
                        st.metric(
                            "Potential Support",
                            f"{support:,.0f}"
                            if support is not None else "N/A"
                        )

                    with col2:
                        st.metric(
                            "Potential Resistance",
                            f"{resistance:,.0f}"
                            if resistance is not None else "N/A"
                        )

                    with col3:
                        st.metric(
                            "Aggregate PCR",
                            f"{pcr:.2f}"
                        )

                    # OI ADDITIONS

                    st.markdown("### Open Interest Changes")

                    ce_additions = df[
                        df["CE Change OI"] > 0
                    ]

                    pe_additions = df[
                        df["PE Change OI"] > 0
                    ]

                    col1, col2 = st.columns(2)

                    with col1:

                        if not ce_additions.empty:

                            ce_row = ce_additions.loc[
                                ce_additions[
                                    "CE Change OI"
                                ].idxmax()
                            ]

                            st.metric(
                                "Largest Call OI Addition",
                                f"{ce_row['Strike']:,.0f}",
                                f"+{ce_row['CE Change OI']:,.0f}"
                            )

                        else:
                            st.info(
                                "No positive Call OI change."
                            )

                    with col2:

                        if not pe_additions.empty:

                            pe_row = pe_additions.loc[
                                pe_additions[
                                    "PE Change OI"
                                ].idxmax()
                            ]

                            st.metric(
                                "Largest Put OI Addition",
                                f"{pe_row['Strike']:,.0f}",
                                f"+{pe_row['PE Change OI']:,.0f}"
                            )

                        else:
                            st.info(
                                "No positive Put OI change."
                            )

                    st.caption(
                        "Support and resistance are potential OI-based "
                        "levels, not guaranteed price barriers. OI changes "
                        "are calculated against Upstox previous OI."
                    )

                    st.subheader("Complete Option Chain")

                    st.dataframe(
                        df,
                        use_container_width=True,
                        hide_index=True
                    )

                    st.download_button(
                        "Download Option Chain CSV",
                        df.to_csv(index=False),
                        f"{index_name.replace(' ', '_')}_option_chain.csv"
                    )

                else:
                    st.warning(
                        "Upstox returned an empty option chain."
                    )

            except Exception as ex:
                st.error(
                    f"Option-chain request failed: {ex}"
                )

    else:
        st.info(
            f"Tap Load {index_name} Expiries first."
        )

else:
    st.info(
        "Enter your Upstox access token in the sidebar."
    )
if entry>0 and stop>0:
    loss=max(0,entry-stop)*qty
    st.metric("Estimated loss at stop (before charges/slippage)",f"₹{loss:,.2f}")
    st.error("Risk limit breached — reduce size or skip.") if loss>risk_limit else st.success("Within configured risk limit.")
if entry>0 and stop>0 and target>0:
    rr=max(0,target-entry)/max(0.0001,entry-stop)
    st.write(f"Indicative reward:risk = {rr:.2f}:1")
st.warning("No orders are placed. No signal guarantees profit or prevents slippage, gaps, delays or losses. Use broker-side protection. Paper-trade and validate first.")
st.caption("Indicator counts are a simple checklist, not proven win probabilities. CSV candle interval and quality affect results.")
