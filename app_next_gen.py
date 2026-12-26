"""Next Generation Indian Market Terminal (paper-only prototype entry point)."""
import os
from datetime import datetime, timezone
import streamlit as st
import pandas as pd

from market_universe import list_indexes
from market_stream import UpstoxV3Stream

st.set_page_config(page_title="Next Generation Indian Market Intelligence", page_icon="📊", layout="wide")
st.title("NEXT GENERATION INDIAN MARKET INTELLIGENCE")
st.caption("NSE + BSE | Multi-index monitoring | Seven-engine integration workspace | Paper trading only")

with st.sidebar:
    st.subheader("Market connection")
    token = st.text_input("Upstox access token", type="password", value=os.getenv("UPSTOX_ACCESS_TOKEN", ""))
    feed_mode = st.selectbox("Feed mode", ["full", "ltpc"], index=0)
    selected = st.multiselect("Verified index instruments", [x.code for x in list_indexes() if x.instrument_key],
                              default=["NIFTY50", "BANKNIFTY", "INDIAVIX"])
    st.caption("Unresolved instruments remain disabled until matched against the current broker instrument master.")
    connect = st.button("Connect market feed", type="primary", disabled=not token or not selected)
    disconnect = st.button("Disconnect feed")

if "ng_stream" not in st.session_state:
    st.session_state.ng_stream = None
if connect:
    specs = {x.code: x for x in list_indexes()}
    keys = [specs[c].instrument_key for c in selected if specs[c].instrument_key]
    try:
        st.session_state.ng_stream = UpstoxV3Stream(token, keys, feed_mode)
        st.session_state.ng_stream.start()
        st.session_state.ng_last_ticks = {}
        st.success("Connection requested. Confirm the feed status below before treating data as live.")
    except Exception as exc:
        st.error(f"Unable to start feed: {exc}")
if disconnect and st.session_state.ng_stream:
    st.session_state.ng_stream.stop()
    st.session_state.ng_stream = None

events = []
if st.session_state.ng_stream:
    events = st.session_state.ng_stream.drain()
    if "ng_last_ticks" not in st.session_state:
        st.session_state.ng_last_ticks = {}
    for event in events:
        if event.kind == "message" and isinstance(event.payload, dict):
            st.session_state.ng_last_ticks.update(event.payload.get("feeds", {}))
    state = "CONNECTED" if any(e.kind == "open" for e in events) else "STREAM STARTED / VERIFYING"
    errors = [e.payload for e in events if e.kind == "error"]
    if errors:
        st.error("; ".join(map(str, errors)))
    st.info(f"Feed state: {state} | Last UI event: {events[-1].received_at if events else 'waiting'}")
else:
    st.warning("Market feed disconnected. No live signal or paper entry is permitted.")

tabs = st.tabs(["PRE-MARKET", "MARKETS", "PLAYBOOK", "TRADE / PAPER", "FLOW", "OPTIONS / GREEKS", "SCANNER", "REVIEW / JOURNAL", "GUARDIAN"])
with tabs[0]:
    st.subheader("Pre-market and session readiness")
    st.write("Check market status, overnight context and scheduled events before enabling any practice setup.")
    st.info("Market session calendar and news-event blackout integration are not yet connected.")
with tabs[1]:
    st.subheader("Multi-index market watch")
    specs = list_indexes()
    tick_cache = st.session_state.get("ng_last_ticks", {})
    rows=[]
    for spec in specs:
        key=spec.instrument_key
        feed=tick_cache.get(key, {}) if key else {}
        ltpc=feed.get("ltpc", {}) if isinstance(feed,dict) else {}
        rows.append({"Index":spec.display_name,"Exchange":spec.exchange,"Instrument":key or "Resolve from master",
                     "LTP":ltpc.get("ltp"),"Last trade timestamp":ltpc.get("ltt"),
                     "Status":"Tick received" if ltpc else ("Configured" if key else "Unresolved")})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
with tabs[2]:
    st.subheader("Seven-engine playbook")
    st.write("The existing coordinator and specialist engines remain the source of analytical decisions.")
    st.warning("Cross-index coordinator wiring is not yet enabled. No master conviction score is shown until each engine has current, validated inputs.")
with tabs[3]:
    st.subheader("Paper execution")
    st.write("This terminal build does not send broker orders.")
    st.warning("Paper entry is intentionally disabled in this interface until the selected option contract has a fresh two-sided quote and the execution ledger is wired.")
with tabs[4]:
    st.subheader("Institutional flow")
    st.info("Futures OI, volume and market breadth require instrument-specific validated data. Missing fields are shown as unavailable, not zero.")
with tabs[5]:
    st.subheader("Options and Greeks")
    st.info("Option contracts must be resolved from current expiry and lot-size metadata. Do not infer strikes or lot sizes.")
with tabs[6]:
    st.subheader("Opportunity scanner")
    st.info("Scanner remains in observation mode until cross-index engine validation is complete.")
with tabs[7]:
    st.subheader("Review and journal")
    st.info("Persistent paper-trade journal integration is pending.")
with tabs[8]:
    st.subheader("Guardian")
    st.write("Safety policy: stale feed = no new entries; invalid bid/ask = no simulated fill; unresolved instrument = no subscription; no live broker order placement.")
    st.write("UTC now:", datetime.now(timezone.utc).isoformat())
