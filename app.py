import streamlit as st
import pandas as pd, numpy as np, requests
from datetime import date
import streamlit.components.v1 as components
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
st.subheader("1. TradingView NIFTY chart")
components.iframe("https://www.tradingview.com/widgetembed/?symbol=NSE%3ANIFTY&interval=5&hidesidetoolbar=0&theme=light&style=1&timezone=Asia%2FKolkata&withdateranges=1&hideideas=1",height=460,scrolling=False)
st.subheader("2. Automatic Upstox Indicator Analysis")

candle_index = st.selectbox(
    "Select Index for Technical Analysis",
    ["NIFTY 50", "BANK NIFTY"]
)

candle_key = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}[candle_index]

if st.button("Fetch 5-Minute Candle Data"):

    if not token:
        st.error("Please enter your Upstox access token in the sidebar.")

    else:
        try:
            encoded_key = candle_key.replace("|", "%7C").replace(" ", "%20")

            to_date = date.today().isoformat()
            from_date = (
                date.today() - pd.Timedelta(days=25)
            ).isoformat()

            url = (
                f"https://api.upstox.com/v3/historical-candle/"
                f"{encoded_key}/minutes/5/{to_date}/{from_date}"
            )

            headers = {
                "Accept": "application/json",
                "Authorization": f"Bearer {token}"
            }

            response = requests.get(
                url,
                headers=headers,
                timeout=30
            )

            response.raise_for_status()

            candles = response.json().get("data", {}).get("candles", [])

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

                d["time"] = pd.to_datetime(d["time"])

                d = d.sort_values("time").reset_index(drop=True)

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

futures_index = st.selectbox(
    "Select Futures Index",
    ["NIFTY", "BANKNIFTY"]
)

if st.button("Fetch Futures Volume and VWAP"):

    if not token:
        st.error("Please enter your Upstox access token.")

    else:
        try:
            headers = {
                "Accept": "application/json",
                "Authorization": f"Bearer {token}"
            }

            search_url = "https://api.upstox.com/v2/instruments/search"

            params = {
                "query": futures_index,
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
            ]

            if not contracts:
                st.warning("No active futures contract found.")
            else:
                contracts.sort(key=lambda item: item["expiry"])

                future = contracts[0]

                future_key = future["instrument_key"]

                st.info(
                    f"Selected contract: {future['trading_symbol']}"
                )

                encoded_key = (
                    future_key.replace("|", "%7C")
                )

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
                    st.warning("No futures candle data returned.")
                else:
                    fd = pd.DataFrame(
                        candles,
                        columns=[
                            "time", "open", "high", "low",
                            "close", "volume", "oi"
                        ]
                    )

                    fd["time"] = pd.to_datetime(fd["time"])

                    fd = fd.sort_values("time").reset_index(drop=True)

                    for col in [
                        "open", "high", "low", "close", "volume"
                    ]:
                        fd[col] = pd.to_numeric(
                            fd[col], errors="coerce"
                        )

                    fd = fd.dropna(
                        subset=["close", "volume", "high", "low"]
                    )

                    typical_price = (
                        fd["high"] + fd["low"] + fd["close"]
                    ) / 3

                    session = fd["time"].dt.date

                    pv = (
                        typical_price * fd["volume"]
                    ).groupby(session).cumsum()

                    vol = fd["volume"].groupby(session).cumsum()

                    fd["vwap"] = pv / vol.replace(0, float("nan"))

                    latest = fd.iloc[-1]

                    a, b, c = st.columns(3)

                    a.metric(
                        "Futures Price",
                        f"{latest['close']:,.2f}"
                    )

                    b.metric(
                        "Futures VWAP",
                        f"{latest['vwap']:,.2f}"
                        if pd.notna(latest["vwap"])
                        else "Unavailable"
                    )

                    c.metric(
                        "Latest Volume",
                        f"{latest['volume']:,.0f}"
                    )

                    st.subheader("Futures Price and VWAP")

                    st.line_chart(
                        fd.set_index("time")[["close", "vwap"]]
                    )

                    st.dataframe(
                        fd.tail(10),
                        use_container_width=True
                    )

        except Exception as ex:
            st.error(f"Futures data error: {ex}")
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
            expiries = sorted(set(
                x["expiry"] for x in contracts if x.get("expiry")
            ))

            st.session_state["nifty_expiries"] = expiries

            if expiries:
                st.success(f"{len(expiries)} expiry dates loaded.")
            else:
                st.warning("No expiry dates returned by Upstox.")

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
                st.dataframe(
                    df,
                    use_container_width=True,
                    hide_index=True
                )
                st.download_button(
                    "Download chain CSV",
                    df.to_csv(index=False),
                    "nifty_option_chain.csv"
                )
            else:
                st.warning("Upstox returned an empty option chain.")

        except Exception as ex:
            st.error(f"Option-chain request failed: {ex}")
else:
    st.info("Enter your token and tap Load NIFTY Expiries.")
if entry>0 and stop>0:
    loss=max(0,entry-stop)*qty
    st.metric("Estimated loss at stop (before charges/slippage)",f"₹{loss:,.2f}")
    st.error("Risk limit breached — reduce size or skip.") if loss>risk_limit else st.success("Within configured risk limit.")
if entry>0 and stop>0 and target>0:
    rr=max(0,target-entry)/max(0.0001,entry-stop)
    st.write(f"Indicative reward:risk = {rr:.2f}:1")
st.warning("No orders are placed. No signal guarantees profit or prevents slippage, gaps, delays or losses. Use broker-side protection. Paper-trade and validate first.")
st.caption("Indicator counts are a simple checklist, not proven win probabilities. CSV candle interval and quality affect results.")
