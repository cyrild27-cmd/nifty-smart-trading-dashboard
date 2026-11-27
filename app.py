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
st.subheader("2. Indicator analysis from candle CSV")
st.write("Upload regular OHLCV candles with columns open, high, low, close, volume; optional time column.")
f=st.file_uploader("NIFTY candle CSV",type=["csv"])
if f:
    d=pd.read_csv(f); d.columns=[x.strip().lower() for x in d.columns]
    req={"open","high","low","close","volume"}
    if not req.issubset(d.columns): st.error("Required columns: open, high, low, close, volume")
    else:
        for c in req: d[c]=pd.to_numeric(d[c],errors="coerce")
        d=d.dropna(subset=list(req)).copy()
        d["ema9"]=d.close.ewm(span=9,adjust=False).mean()
        d["ema20"]=d.close.ewm(span=20,adjust=False).mean()
        d["ema50"]=d.close.ewm(span=50,adjust=False).mean()
        delta=d.close.diff(); gain=delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean()
        loss=(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean()
        d["rsi14"]=100-100/(1+gain/loss.replace(0,np.nan))
        tp=(d.high+d.low+d.close)/3
        d["vwap"]=(tp*d.volume).cumsum()/d.volume.replace(0,np.nan).cumsum()
        m=d.close.ewm(span=12,adjust=False).mean()-d.close.ewm(span=26,adjust=False).mean()
        d["macd"]=m; d["macd_signal"]=m.ewm(span=9,adjust=False).mean()
        x=d.iloc[-1]
        bull=sum([x.close>x.vwap,x.ema9>x.ema20,x.ema20>x.ema50,x.rsi14>55,x.macd>x.macd_signal])
        bear=sum([x.close<x.vwap,x.ema9<x.ema20,x.ema20<x.ema50,x.rsi14<45,x.macd<x.macd_signal])
        a,b,c,e=st.columns(4); a.metric("Latest close",f"{x.close:,.2f}"); b.metric("VWAP",f"{x.vwap:,.2f}")
        c.metric("RSI 14",f"{x.rsi14:.1f}"); e.metric("MACD",f"{x.macd:.2f}")
        st.write(f"Bullish checklist: {bull}/5 | Bearish checklist: {bear}/5")
        if bull>=4: st.success("Bullish conditions aligned in uploaded data — not a buy instruction.")
        elif bear>=4: st.error("Bearish conditions aligned in uploaded data — not a sell instruction.")
        else: st.warning("Mixed conditions: WAIT for confirmation.")
        st.line_chart(d.set_index("time")[["close","ema9","ema20","ema50","vwap"]] if "time" in d else d[["close","ema9","ema20","ema50","vwap"]])
        st.dataframe(d.tail(15),use_container_width=True)
st.subheader("3. Upstox NIFTY option chain")

index_name = st.selectbox(
    "Select Trading Index",
    ["NIFTY 50", "BANK NIFTY"]
)

instrument_key = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}[index_name]
token = st.text_input(
    "Enter Upstox Access Token",
    type="password"
)

if token:
    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }

    if st.button("Load NIFTY Expiries"):
        try:
            r = requests.get(
                "https://api.upstox.com/v2/option/contract",
                params={"instrument_key": "NSE_INDEX|Nifty 50"},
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
                    "instrument_key": "NSE_INDEX|Nifty 50",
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
