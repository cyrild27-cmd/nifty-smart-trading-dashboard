"""Next Generation Indian Market Terminal — read-only data and paper-only workspace."""
import os
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import streamlit as st
import pandas as pd
from streamlit_autorefresh import st_autorefresh

from market_universe import list_indexes
from instrument_master import load_instrument_master, resolve_index
from market_stream import UpstoxV3Stream, extract_ltpc, extract_best_quote, extract_server_timestamp
from upstox_options import fetch_option_contracts, fetch_option_chain, option_chain_frame
from market_chart import fetch_upstox_candles, add_technical_indicators
from market_chart_view import build_market_chart
from live_market_state import apply_ltp_tick
from paper_ledger import PaperLedger
from paper_execution import open_long_option, mark_position, close_position, PaperPosition, validate_quote
from historical_replay import replay_ema_supertrend
from veteran_strategies import evaluate_veteran_strategies
from backtesting import backtest_veteran_strategy, compare_veteran_strategies
from strategy_validation import validate_index_strategy_out_of_sample
from engine_coordinator import coordinate_indices
from multi_index_intelligence import run_multi_index_analysis

IST = ZoneInfo("Asia/Kolkata")


def configured_paper_database_url():
    try:
        return str(st.secrets.get("PAPER_DATABASE_URL", "") or os.getenv("PAPER_DATABASE_URL", ""))
    except Exception:
        return str(os.getenv("PAPER_DATABASE_URL", ""))

@st.cache_data(ttl=60, show_spinner=False)
def cached_option_contracts(token: str, underlying_key: str):
    return fetch_option_contracts(token, underlying_key)

@st.cache_data(ttl=30, show_spinner=False)
def cached_option_chain(token: str, underlying_key: str, expiry: str):
    return option_chain_frame(fetch_option_chain(token, underlying_key, expiry))

@st.cache_data(ttl=60, show_spinner=False)
def cached_chart_data(token: str, instrument_key: str, timeframe: str):
    candles, source = fetch_upstox_candles(token, instrument_key, timeframe)
    return add_technical_indicators(candles), source
st.set_page_config(page_title="Next Generation Indian Market Intelligence", page_icon="📊", layout="wide")

st.markdown("""
<style>
:root { --ng-accent: #16a085; }
.block-container { padding-top: 1.05rem; padding-bottom: 2rem; max-width: 1600px; }
h1 { font-size: clamp(1.35rem, 2.4vw, 2.0rem) !important; letter-spacing: .015em; }
h2, h3 { letter-spacing: .01em; }
[data-testid="stCaptionContainer"] { line-height: 1.35; }
[data-testid="stMetric"] {
  background: rgba(128,128,128,.075); border: 1px solid rgba(128,128,128,.18);
  padding: .65rem .8rem; border-radius: .7rem; min-height: 86px;
}
[data-testid="stMetricValue"] { font-size: clamp(1.05rem, 2vw, 1.55rem); }
/* Native Streamlit navigation is intentionally left unstyled for reliable touch input. */
[data-testid="stDataFrame"] { border: 1px solid rgba(128,128,128,.18); border-radius: .65rem; }
div[data-testid="stVerticalBlock"] > div:has(> div[data-testid="stPlotlyChart"]) {
  border: 1px solid rgba(128,128,128,.18); border-radius: .75rem; padding: .25rem;
}
@media (max-width: 700px) {
  .block-container { padding-left: .65rem; padding-right: .65rem; }
  [data-testid="stMetric"] { padding: .45rem .55rem; min-height: 75px; }
}
</style>
""", unsafe_allow_html=True)
st.title("INDIAN MARKET INTELLIGENCE")
st.caption("NSE + BSE  ·  Multi-index terminal  ·  Paper trading only")

for key, default in {
    "ng_stream": None, "ng_last_ticks": {}, "ng_master_rows": {},
    "ng_master_loaded_at": {}, "ng_resolved": {}, "ng_selected": [],
    "ng_tick_received_at": {}, "ng_tick_source_at": {},
    "ng_engine_results": {}, "ng_engine_attempt_signature": None,
    "ng_process_boot_id": str(uuid.uuid4()),
}.items():
    if key not in st.session_state:
        st.session_state[key] = default

# Streamlit can retain Python objects in session_state across hot deployments.
# Discard a stream created by an older adapter version before reading its fields.
_existing_stream = st.session_state.get("ng_stream")
if _existing_stream is not None and getattr(_existing_stream, "_api_version", None) != 2:
    try:
        _existing_stream.stop()
    except Exception:
        pass
    st.session_state.ng_stream = None
    st.session_state.ng_last_ticks = {}

try:
    secret_token = st.secrets.get("UPSTOX_ACCESS_TOKEN", "")
except Exception:
    secret_token = ""
with st.sidebar:
    st.subheader("Market connection")
    token = secret_token or st.text_input(
        "Upstox access token", type="password",
        value=os.getenv("UPSTOX_ACCESS_TOKEN", ""),
        help="A saved Streamlit secret takes priority. Never share this token in chat or GitHub."
    )
    if secret_token:
        st.success("Upstox token loaded from Streamlit Secrets.")
    feed_mode = st.selectbox("Feed mode", ["full", "ltpc"], index=0)
    refresh_master = st.button("Refresh NSE + BSE instrument masters")
    st.caption("Only exact matches from the current broker instrument master can be subscribed.")
    if refresh_master:
        with st.spinner("Downloading current NSE and BSE instrument masters…"):
            try:
                for exchange in ("NSE", "BSE"):
                    rows, loaded_at = load_instrument_master(exchange)
                    st.session_state.ng_master_rows[exchange] = rows
                    st.session_state.ng_master_loaded_at[exchange] = loaded_at
                resolved = {}
                for spec in list_indexes():
                    rows = st.session_state.ng_master_rows.get(spec.exchange, [])
                    record = resolve_index(rows, exchange=spec.exchange,
                                           aliases=(spec.display_name, *spec.aliases))
                    if record:
                        resolved[spec.code] = record["instrument_key"]
                st.session_state.ng_resolved = resolved
                st.session_state.ng_selected = [
                    code for code in ("NIFTY50", "BANKNIFTY", "SENSEX", "INDIAVIX")
                    if code in resolved
                ]
                st.success(f"Instrument master refreshed. {len(resolved)} exact index matches resolved.")
            except Exception as exc:
                st.error(f"Instrument-master refresh failed: {type(exc).__name__}: {exc}")
    for exchange, loaded_at in st.session_state.ng_master_loaded_at.items():
        st.caption(f"{exchange} master loaded: {loaded_at}")
    resolved_codes = list(st.session_state.ng_resolved)
    selected = st.multiselect(
        "Verified index instruments", resolved_codes,
        default=[c for c in st.session_state.ng_selected if c in resolved_codes],
        format_func=lambda c: next(x.display_name for x in list_indexes() if x.code == c)
    )
    st.session_state.ng_selected = selected
    connect = st.button("Connect market feed", type="primary",
                        disabled=not token or not selected or st.session_state.ng_stream is not None)
    disconnect = st.button("Disconnect feed", disabled=st.session_state.ng_stream is None)

if connect:
    keys = [st.session_state.ng_resolved[c] for c in selected]
    try:
        stream = UpstoxV3Stream(token, keys, feed_mode)
        st.session_state.ng_stream = stream
        stream.start()
        st.session_state.ng_last_ticks = {}
        st.success("Connection requested. Waiting for Upstox WebSocket confirmation.")
    except Exception as exc:
        st.session_state.ng_stream = None
        st.error(f"Unable to start feed: {type(exc).__name__}: {exc}")
if disconnect and st.session_state.ng_stream:
    st.session_state.ng_stream.stop()
    st.session_state.ng_stream = None
    st.session_state.ng_last_ticks = {}

stream = st.session_state.ng_stream
if stream:
    st_autorefresh(interval=2000, key="ng_feed_refresh")
    events = stream.drain()
    for event in events:
        if event.kind == "message" and isinstance(event.payload, dict):
            feeds = event.payload.get("feeds", {})
            if isinstance(feeds, dict):
                for instrument_key, feed_payload in feeds.items():
                    st.session_state.ng_last_ticks[instrument_key] = feed_payload
                    st.session_state.ng_tick_received_at[instrument_key] = datetime.now(IST)
                    st.session_state.ng_tick_source_at[instrument_key] = extract_server_timestamp(event.payload)
    stream_status = getattr(stream, "status", "UNKNOWN")
    last_message_at = getattr(stream, "last_message_at", None)
    last_error = getattr(stream, "last_error", None)
    if stream_status == "CONNECTED":
        st.success(f"Upstox WebSocket connected | Last message: {last_message_at or 'waiting for first tick'}")
    elif stream_status == "ERROR":
        st.error(f"Market feed error: {last_error or 'Unknown connection error'}")
    else:
        st.warning(f"Market feed status: {stream_status}. No paper entry is permitted until connection and fresh quotes are verified.")
else:
    st.warning("Market feed disconnected. No live signal or paper entry is permitted.")

# Monitor open paper positions on every live-feed rerun, regardless of which
# dashboard section is selected. This avoids pausing simulated SL/target checks
# merely because the user navigated away from the PAPER section.
if stream and getattr(stream, "status", "") == "CONNECTED":
    try:
        monitor_url = configured_paper_database_url()
        monitor_ledger = PaperLedger(
            monitor_url or st.session_state.get("ng_ledger_path", "data/paper_ledger.sqlite3")
        )
        for open_record in monitor_ledger.trades("OPEN"):
            open_position = PaperPosition(**open_record)
            open_feed = st.session_state.ng_last_ticks.get(open_position.instrument_key, {})
            open_received = st.session_state.ng_tick_received_at.get(open_position.instrument_key)
            open_source_stamp = st.session_state.ng_tick_source_at.get(open_position.instrument_key)
            open_quote = extract_best_quote(
                open_feed,
                open_source_stamp or (open_received.isoformat() if open_received else None)
            )
            if open_quote:
                closed_position, _ = mark_position(
                    open_position, open_quote,
                    exit_slippage_per_unit=0.05, exit_charge_rate=0.0005
                )
                if closed_position.status == "CLOSED":
                    monitor_ledger.record_update(closed_position)
                    st.session_state["ng_last_auto_exit"] = (
                        closed_position.exit_reason, closed_position.net_pnl,
                        closed_position.instrument_key, closed_position.exit_time
                    )
    except Exception as monitor_error:
        st.session_state["ng_paper_monitor_error"] = (
            f"{type(monitor_error).__name__}: {monitor_error}"
        )

sections = ["OVERVIEW", "MARKETS", "CHARTS", "PLAYBOOK", "PAPER", "FLOW", "OPTIONS", "SCANNER", "JOURNAL", "GUARDIAN", "VETERAN STRATEGIES", "BACKTESTING"]
active_section = st.selectbox("DASHBOARD SECTION", sections, key="ng_active_section")
if active_section == "OVERVIEW":
    st.subheader("SESSION READINESS")
    now = datetime.now(IST)
    weekday = now.weekday() < 5
    in_session = weekday and (now.hour, now.minute) >= (9, 15) and (now.hour, now.minute) <= (15, 30)
    st.write(f"India local time: {now.strftime('%d %b %Y, %I:%M:%S %p IST')}")
    st.metric("Indicative weekday session window", "Within hours" if in_session else "Outside regular hours")
    st.info("Exchange holiday calendar, special sessions, overnight context and news-event blackout are not connected. Session status is therefore indicative only, not an exchange-confirmed market status.")
if active_section == "MARKETS":
    st.subheader("MARKET WATCH")
    tick_cache = st.session_state.ng_last_ticks

    rows = []
    now_ist = datetime.now(IST)
    for spec in list_indexes():
        key = st.session_state.ng_resolved.get(spec.code)
        feed = tick_cache.get(key, {}) if key else {}
        ltpc = extract_ltpc(feed)
        received_at = st.session_state.ng_tick_received_at.get(key) if key else None
        age_seconds = (now_ist - received_at).total_seconds() if received_at else None
        if not key:
            status = "Unresolved — refresh master"
        elif not ltpc:
            status = "Resolved · awaiting first tick"
        elif age_seconds is not None and age_seconds > 15:
            status = f"Stale tick · {int(age_seconds)}s"
        else:
            status = "LIVE · tick received"
        rows.append({
            "Index": spec.display_name, "Exchange": spec.exchange,
            "Instrument key": key or "Not resolved",
            "LTP": ltpc.get("ltp"), "Last trade time": ltpc.get("ltt"),
            "Tick received (IST)": received_at.strftime("%H:%M:%S") if received_at else "—",
            "Feed status": status
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    st.caption("Resolved means the instrument key is mapped. LIVE requires an actual WebSocket tick; stale or missing ticks are never treated as live.")

if active_section == "PLAYBOOK":
    st.subheader("SEVEN-ENGINE PLAYBOOK")
    st.caption("Runs the existing market-regime, technical, futures, options, news, risk, validation and combined-intelligence engines independently for each resolved index.")
    if not token or not st.session_state.ng_resolved:
        st.info("Load your protected Upstox token and resolve the current instrument masters to run the engines.")
    else:
        engine_signature = tuple(sorted(st.session_state.ng_resolved.items()))
        auto_run_required = (
            st.session_state.get("ng_engine_attempt_signature") != engine_signature
        )
        refresh_engines = st.button("REFRESH SEVEN-ENGINE ANALYSIS", type="primary", key="ng_run_engines")
        if auto_run_required or refresh_engines:
            with st.spinner("Fetching validated index, futures, options and news context…"):
                try:
                    st.session_state.ng_engine_results = run_multi_index_analysis(token, st.session_state.ng_resolved)
                    st.session_state.ng_engine_attempt_signature = engine_signature
                except Exception as engine_error:
                    st.session_state.ng_engine_attempt_signature = engine_signature
                    st.error(f"Engine run failed safely: {type(engine_error).__name__}: {engine_error}")
    engine_results = st.session_state.get("ng_engine_results", {})
    if engine_results:
        engine_rows = []
        for code, result in engine_results.items():
            report = result.get("decision_report", {})
            engine_rows.append({"Index": result.get("index", code),
                "Decision": result.get("decision", "WAIT"),
                "Direction": result.get("direction", "NEUTRAL"),
                "Candles": result.get("candles", 0),
                "Index OOS test": result.get("strategy_validation", {}).get("status", "NOT RUN"),
                "Paper eligible": bool(result.get("paper_trade_eligible", False)),
                "Data / engine issues": "; ".join(result.get("engine_errors", {}).values()) or "—"})
        st.dataframe(pd.DataFrame(engine_rows), use_container_width=True, hide_index=True)
        for code, result in engine_results.items():
            with st.expander(f"{result.get('index', code)} · {result.get('decision', 'WAIT')}"):
                st.write(result.get("decision_report", {}).get("explanation", result.get("reason", "")))
                st.json(result.get("decision_report", {}).get("engines", {}))
                st.write("Out-of-sample research:", result.get("strategy_validation", {}))
                st.write("Warnings:", result.get("decision_report", {}).get("warnings", []))
    st.warning("Paper eligibility remains blocked until independent executable option quotes, portfolio risk approval and out-of-sample strategy validation pass. A market-analysis result is not a trade approval.")
if active_section == "CHARTS":
    st.subheader("CHART WORKSPACE")
    st.caption("Candles · Volume · EMA · VWAP · SuperTrend · Bollinger Bands · RSI · MACD")
    chart_specs = [x for x in list_indexes() if x.code in st.session_state.ng_resolved]
    if not token:
        st.warning("Load your Upstox access token through Streamlit Secrets to retrieve chart candles.")
    elif not chart_specs:
        st.warning("Refresh NSE + BSE instrument masters first. Only verified index instruments can be charted.")
    else:
        chart_labels = {x.display_name: x for x in chart_specs}
        chart_default = next((x.display_name for x in chart_specs if x.code == "NIFTY50"), chart_specs[0].display_name)
        c1, c2, c3 = st.columns([2, 1, 1])
        with c1:
            chart_label = st.selectbox("Chart instrument", list(chart_labels), index=list(chart_labels).index(chart_default), key="ng_chart_index")
        with c2:
            chart_tf = st.selectbox("Timeframe", ["1", "3", "5", "15", "30", "60", "1D"], index=2, key="ng_chart_tf")
        with c3:
            chart_refresh = st.button("Refresh chart", key="ng_chart_refresh", type="primary")
        selected_chart_spec = chart_labels[chart_label]
        chart_key = st.session_state.ng_resolved[selected_chart_spec.code]
        chart_overlays = st.multiselect(
            "Price overlays",
            ["EMA 9", "EMA 20", "EMA 50", "EMA 200", "VWAP", "SuperTrend", "Bollinger Bands"],
            default=["EMA 9", "EMA 20", "SuperTrend"],
            key="ng_chart_overlays",
        )
        visible_candles = st.select_slider("Candles on screen", options=[40, 60, 80, 100, 120], value=60, key="ng_visible_candles")
        show_chart_signals = st.checkbox("Show confirmed technical BUY / SELL markers", value=True, key="ng_chart_signals")
        if chart_refresh:
            cached_chart_data.clear()
        try:
            with st.spinner("Loading and validating Upstox candles…"):
                chart_df, chart_source = cached_chart_data(token, chart_key, chart_tf)
            chart_df = chart_df.copy()
            latest_tick = extract_ltpc(st.session_state.ng_last_ticks.get(chart_key, {}))
            tick_received = st.session_state.ng_tick_received_at.get(chart_key)
            if latest_tick and tick_received and chart_tf != "1D":
                try:
                    chart_df = apply_ltp_tick(chart_df, latest_tick, int(chart_tf), tick_received)
                    chart_df = add_technical_indicators(chart_df)
                    chart_source += " + WebSocket LTP candle update"
                except (TypeError, ValueError) as tick_error:
                    st.warning(f"Live tick not applied to chart: {tick_error}")
            if len(chart_df) < 30:
                st.warning(f"Only {len(chart_df)} valid candles returned. Longer-period indicators may not be ready.")
            latest = chart_df.iloc[-1]
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Latest close", f"{float(latest['close']):,.2f}")
            m2.metric("RSI 14", "Unavailable" if pd.isna(latest.get("rsi14")) else f"{float(latest['rsi14']):.1f}")
            m3.metric("ATR 14", "Unavailable" if pd.isna(latest.get("atr14")) else f"{float(latest['atr14']):.2f}")
            m4.metric("Candles", f"{len(chart_df):,}")
            chart_fig = build_market_chart(chart_df, f"{chart_label} · {chart_tf} · Upstox V3", overlays=chart_overlays, show_signals=show_chart_signals, max_candles=int(visible_candles))
            st.plotly_chart(chart_fig, use_container_width=True, config={
                "displayModeBar": True, "displaylogo": False, "scrollZoom": True,
                "responsive": True, "modeBarButtonsToRemove": ["lasso2d", "select2d"],
                "modeBarButtonsToAdd": ["drawline", "drawopenpath", "drawrect", "drawcircle", "eraseshape"],
            })
            st.caption(f"Data source: {chart_source}. Latest candle: {latest['time']}. Cache refresh interval: 60 seconds.")
            st.caption("EMA, VWAP, SuperTrend and Bollinger overlays are plotted over the candles. RSI and MACD remain in lower panels because they use different scales. Confirmed BUY/SELL labels use closed candles only; the forming candle is excluded.")
            st.caption(f"Showing the latest {min(len(chart_df), int(visible_candles))} candles. Historical OHLC is cached for 60 seconds; WebSocket LTP updates the active candle only. This is not exchange-complete tick-by-tick OHLC.")
        except Exception as exc:
            st.error(f"Chart data unavailable: {type(exc).__name__}: {exc}")
            st.info("Verify the token, instrument resolution and Upstox candle API access. No synthetic candles are generated.")

if active_section == "PAPER":
    st.subheader("PAPER TRADING")
    st.write("Simulation only — no broker order endpoints are called.")
    st.warning("New entries require a live WebSocket option quote with positive two-sided depth, a fresh receive timestamp, verified contract lot size, sufficient virtual cash and risk approval.")
    try:
        ledger_url = configured_paper_database_url()
        ledger = PaperLedger(ledger_url or st.session_state.get("ng_ledger_path", "data/paper_ledger.sqlite3"))
        initial_cash = st.number_input("Virtual starting capital (₹)", min_value=10000.0, value=100000.0, step=5000.0, key="ng_virtual_cash")
        max_risk = st.number_input("Maximum risk per trade (₹)", min_value=100.0, value=7500.0, step=250.0, key="ng_max_risk")
        closed = [x for x in ledger.trades() if x.get("status") == "CLOSED"]
        opened = [x for x in ledger.trades("OPEN")]
        realised = sum(float(x.get("net_pnl", 0) or 0) for x in closed)
        deployed = sum(
            float(x.get("entry_price", 0)) * int(x.get("quantity", 0))
            + float(x.get("charges", 0) or 0)
            for x in opened
        )
        available_cash = initial_cash + realised - deployed
        p1,p2,p3 = st.columns(3)
        p1.metric("Available virtual cash", f"₹{available_cash:,.2f}")
        p2.metric("Realised net P&L", f"₹{realised:,.2f}")
        p3.metric("Open positions", len(opened))

        paper_specs = [x for x in list_indexes() if x.derivatives_expected and x.code in st.session_state.ng_resolved]
        if not token or not paper_specs:
            st.info("Resolve an index with verified listed derivatives and load the protected Upstox token first.")
        else:
            paper_labels = {x.display_name:x for x in paper_specs}
            paper_name = st.selectbox("Underlying", list(paper_labels), key="ng_paper_underlying")
            paper_spec = paper_labels[paper_name]
            paper_underlying = st.session_state.ng_resolved[paper_spec.code]
            paper_contracts = cached_option_contracts(token, paper_underlying)
            paper_expiries = sorted({str(x["_expiry_date"]) for x in paper_contracts})
            if paper_expiries:
                paper_expiry = st.selectbox("Contract expiry", paper_expiries, key="ng_paper_expiry")
                exp_contracts = [x for x in paper_contracts if str(x["_expiry_date"]) == paper_expiry]
                contract_labels = {f"{x.get('strike_price')} {x.get('instrument_type')}":x for x in exp_contracts}
                contract_label = st.selectbox("Verified option contract", list(contract_labels), key="ng_paper_contract")
                contract = contract_labels[contract_label]
                option_key = contract["instrument_key"]
                stream_now = st.session_state.get("ng_stream")
                if st.button("Subscribe to this option's live quote", key="ng_subscribe_option",
                             disabled=stream_now is None or getattr(stream_now,"status","") != "CONNECTED"):
                    try:
                        stream_now.subscribe([option_key], "full")
                        st.success("Option subscription requested. Wait for a fresh two-sided quote.")
                    except Exception as subscribe_error:
                        st.error(f"Option subscription failed: {subscribe_error}")
                option_feed = st.session_state.ng_last_ticks.get(option_key, {})
                received = st.session_state.ng_tick_received_at.get(option_key)
                option_source_stamp = st.session_state.ng_tick_source_at.get(option_key)
                executable = extract_best_quote(
                    option_feed,
                    option_source_stamp or (received.isoformat() if received else None)
                )
                valid, quote_reason = validate_quote(executable, 5.0) if executable else (False, "No executable bid/ask received from the option WebSocket.")
                if valid:
                    st.success(f"Fresh option quote · Bid ₹{float(executable['bid']):.2f} · Ask ₹{float(executable['ask']):.2f}")
                else:
                    st.warning(f"Paper entry blocked: {quote_reason}")
                if contract.get("lot_size"):
                    lot_size = int(contract["lot_size"])
                    lots = st.number_input("Lots", min_value=1, value=1, step=1, key="ng_paper_lots")
                    quantity = int(lots)*lot_size
                    entry_ask = float(executable["ask"]) if valid else 0.0
                    stop_default = max(0.05, entry_ask*0.90) if entry_ask else 1.0
                    stop_price = st.number_input("Stop-loss premium", min_value=0.05, value=float(stop_default), step=0.05, key="ng_paper_sl")
                    target_default = entry_ask + (entry_ask-stop_price)*3 if entry_ask and stop_price < entry_ask else 1.5
                    target_price = st.number_input("Target premium (1:3 template)", min_value=0.10, value=float(max(target_default,0.10)), step=0.05, key="ng_paper_target")
                    st.caption("Manual practice order only. This is not a Seven-Engine-approved signal; the combined-intelligence gate remains closed until independent strategy validation is completed.")
                    manual_practice_confirmed = st.checkbox("I understand this is a manual, simulated option purchase and not a live broker order.", key="ng_manual_practice_confirmed")
                    trade_action = f"BUY {str(contract.get('instrument_type', '')).upper()} — OPEN PAPER POSITION"
                    if st.button(trade_action, type="primary", key="ng_open_paper",
                                 disabled=not manual_practice_confirmed or not valid or not executable or available_cash <= 0):
                        position, message = open_long_option(
                            instrument_key=option_key, quote=executable, quantity=quantity, lot_size=lot_size,
                            stop_loss=stop_price, target=target_price, virtual_cash=available_cash,
                            max_risk=max_risk, slippage_per_unit=0.05, entry_charge_rate=0.0005,
                            exit_slippage_per_unit=0.05, exit_charge_rate=0.0005)
                        if position:
                            ledger.record_open(position)
                            st.success(message)
                            st.rerun()
                        else:
                            st.error(message)
            else:
                st.warning("No verified future option expiry returned by Upstox.")
        # Stop/target monitoring runs globally on every live-feed refresh, not only in this tab.
        last_auto_exit = st.session_state.get("ng_last_auto_exit")
        if last_auto_exit:
            reason, pnl, instrument, exit_time = last_auto_exit
            st.info(f"Latest automatic paper exit: {reason} · {instrument} · Net P&L ₹{pnl:,.2f}")
        monitor_error = st.session_state.get("ng_paper_monitor_error")
        if monitor_error:
            st.warning(f"Paper exit monitor issue: {monitor_error}")
        current_open = ledger.trades("OPEN")
        if current_open:
            st.subheader("Open positions · live paper P&L · SELL / CLOSE")
            open_pnl_rows = []
            for record in current_open:
                position = PaperPosition(**record)
                feed = st.session_state.ng_last_ticks.get(position.instrument_key, {})
                received = st.session_state.ng_tick_received_at.get(position.instrument_key)
                close_source_stamp = st.session_state.ng_tick_source_at.get(position.instrument_key)
                close_quote = extract_best_quote(
                    feed,
                    close_source_stamp or (received.isoformat() if received else None)
                )
                quote_ok, close_reason = validate_quote(close_quote, 5.0) if close_quote else (False, "No fresh two-sided quote.")
                if quote_ok:
                    bid = float(close_quote["bid"])
                    estimated_exit = max(0.0, bid - 0.05)
                    estimated_exit_charges = estimated_exit * position.quantity * 0.0005
                    estimated_net = ((estimated_exit - position.entry_price) * position.quantity
                                     - float(position.charges) - estimated_exit_charges)
                    open_pnl_rows.append({
                        "Instrument": position.instrument_key, "Qty": position.quantity,
                        "Entry ₹": position.entry_price, "Live bid ₹": bid,
                        "SL ₹": position.stop_loss, "Target ₹": position.target,
                        "Estimated unrealised net P&L ₹": round(estimated_net, 2),
                        "Quote": "FRESH",
                    })
                else:
                    open_pnl_rows.append({
                        "Instrument": position.instrument_key, "Qty": position.quantity,
                        "Entry ₹": position.entry_price, "Live bid ₹": None,
                        "SL ₹": position.stop_loss, "Target ₹": position.target,
                        "Estimated unrealised net P&L ₹": None,
                        "Quote": f"UNAVAILABLE · {close_reason}",
                    })
                if st.button(f"SELL / CLOSE PAPER POSITION · {position.trade_id[:8]}",
                              key=f"ng_close_{position.trade_id}", disabled=not quote_ok):
                    closed_position, close_message = close_position(
                        position, close_quote, exit_slippage_per_unit=0.05, exit_charge_rate=0.0005)
                    if closed_position.status == "CLOSED":
                        ledger.record_update(closed_position)
                        st.success(f"{close_message} · Net P&L ₹{closed_position.net_pnl:,.2f}")
                        st.rerun()
                    else:
                        st.error(close_message)
                if not quote_ok:
                    st.caption(f"Manual sell blocked: {close_reason}")
            st.dataframe(pd.DataFrame(open_pnl_rows), use_container_width=True, hide_index=True)
            available_marks = [x["Estimated unrealised net P&L ₹"] for x in open_pnl_rows
                               if x["Estimated unrealised net P&L ₹"] is not None]
            if len(available_marks) == len(open_pnl_rows):
                st.metric("Combined estimated unrealised net P&L", f"₹{sum(available_marks):,.2f}")
            else:
                st.warning("Combined unrealised P&L is incomplete because one or more open positions lack a fresh executable bid/ask quote.")
    except Exception as paper_error:
        st.error(f"Paper trading is blocked safely: {type(paper_error).__name__}: {paper_error}")
if active_section == "FLOW":
    st.subheader("INSTITUTIONAL FLOW")
    st.info("Futures OI, volume and market breadth require instrument-specific validated data. Missing fields remain unavailable, never zero.")
if active_section == "OPTIONS":
    st.subheader("OPTIONS CHAIN & GREEKS")
    st.caption("Read-only Upstox option contracts and option-chain snapshot. Expiry, strike, instrument key and lot size come from the broker response.")
    derivative_specs = [x for x in list_indexes()
                        if x.derivatives_expected and x.code in st.session_state.ng_resolved]
    if not token:
        st.warning("Add the Upstox token through Streamlit Secrets to load option contracts.")
    elif not derivative_specs:
        st.warning("Refresh NSE + BSE instrument masters first. No verified derivatives underlying is available.")
    else:
        if st.session_state.ng_stream is None:
            st_autorefresh(interval=30000, key="ng_option_chain_refresh")
        spec_by_label = {x.display_name: x for x in derivative_specs}
        selected_label = st.selectbox("Underlying index", list(spec_by_label))
        option_spec = spec_by_label[selected_label]
        underlying_key = st.session_state.ng_resolved[option_spec.code]
        try:
            with st.spinner("Loading current option contracts and expiry metadata…"):
                contracts = cached_option_contracts(token, underlying_key)
            expiry_values = sorted({str(c["_expiry_date"]) for c in contracts})
            if not expiry_values:
                st.warning("Upstox returned no valid future expiries for this index.")
            else:
                selected_expiry = st.selectbox("Verified expiry", expiry_values)
                expiry_contracts = [c for c in contracts if str(c["_expiry_date"]) == selected_expiry]
                verified_lots = sorted({int(c["lot_size"]) for c in expiry_contracts if c.get("lot_size")})
                col1, col2, col3 = st.columns(3)
                col1.metric("Contracts returned", len(expiry_contracts))
                col2.metric("Verified lot size(s)", ", ".join(map(str, verified_lots)) if verified_lots else "Unavailable")
                col3.metric("Expiry", selected_expiry)
                if len(verified_lots) != 1:
                    st.warning("Lot-size metadata is missing or inconsistent. Paper execution remains blocked.")
                with st.spinner("Refreshing option-chain snapshot…"):
                    chain_df = cached_option_chain(token, underlying_key, selected_expiry)
                st.caption("Snapshot fields are broker supplied. They are not automatically a fresh executable quote; no simulated fill is enabled from this table.")
                st.dataframe(chain_df, use_container_width=True, hide_index=True)
                st.caption("Displayed bid/ask, OI, volume and Greeks are informational until a separate quote-freshness check confirms an executable two-sided market.")
        except Exception as exc:
            st.error(f"Option-chain retrieval failed: {type(exc).__name__}: {exc}")
            st.info("Check token permissions, underlying support and Upstox API response. Missing data is not replaced with estimates.")
if active_section == "SCANNER":
    st.subheader("HISTORICAL REPLAY")
    st.caption("Research-only replay on historical index candles. This is not an options strategy backtest and excludes spread, charges, slippage and expiry effects.")
    replay_specs = [x for x in list_indexes() if x.code in st.session_state.ng_resolved]
    if token and replay_specs:
        replay_labels = {x.display_name:x for x in replay_specs}
        replay_name = st.selectbox("Replay instrument", list(replay_labels), key="ng_replay_index")
        replay_tf = st.selectbox("Replay timeframe", ["1","3","5","15","30","60"], index=2, key="ng_replay_tf")
        replay_cash = st.number_input("Starting virtual cash (₹)", min_value=1000.0, value=100000.0, step=5000.0)
        replay_qty = st.number_input("Replay units", min_value=1, value=1, step=1)
        if st.button("Run historical replay", key="ng_run_replay"):
            try:
                spec = replay_labels[replay_name]
                raw, _ = fetch_upstox_candles(token, st.session_state.ng_resolved[spec.code], replay_tf)
                prepared = add_technical_indicators(raw)
                result = replay_ema_supertrend(prepared, replay_cash, int(replay_qty), 3.0)
                x1,x2,x3=st.columns(3)
                x1.metric("Replay net P&L", f"₹{result['net_pnl']:,.2f}")
                x2.metric("Ending cash", f"₹{result['ending_cash']:,.2f}")
                x3.metric("Closed trades", len(result["trades"]))
                st.dataframe(pd.DataFrame(result["trades"]), use_container_width=True, hide_index=True)
                st.warning(result["warning"])
            except Exception as replay_error:
                st.error(f"Replay failed closed: {type(replay_error).__name__}: {replay_error}")
    else:
        st.info("Resolve the current instrument master and load your protected Upstox token to run historical replay.")
if active_section == "JOURNAL":
    st.subheader("PERSISTENT PAPER JOURNAL")
    try:
        journal_url = configured_paper_database_url()
        ledger = PaperLedger(journal_url or st.session_state.get("ng_ledger_path", "data/paper_ledger.sqlite3"))
        summary = ledger.summary()
        j1, j2, j3 = st.columns(3)
        j1.metric("Realised net P&L", f"₹{summary['realised_net_pnl']:,.2f}")
        j2.metric("Closed trades", summary["closed_trades"])
        j3.metric("Open trades", summary["open_trades"])
        trade_rows = ledger.trades()
        if trade_rows:
            st.dataframe(pd.DataFrame(trade_rows), use_container_width=True, hide_index=True)
        else:
            st.info("No paper trades recorded yet.")
        st.caption(f"Journal backend: {ledger.backend_name}")
        if ledger.is_postgres:
            st.success("Managed PostgreSQL is configured. Credentials remain in Streamlit Secrets; enable provider backups.")
            st.markdown("**Restart persistence acceptance test**")
            st.caption("Create a marker, restart/reboot the Streamlit app, return to this section, then verify. A pass means the marker survived across app processes.")
            probe_col1, probe_col2 = st.columns(2)
            with probe_col1:
                if st.button("CREATE RESTART TEST MARKER", key="ng_create_pg_probe"):
                    marker_id = ledger.create_restart_probe(st.session_state["ng_process_boot_id"])
                    st.success(f"Marker saved to PostgreSQL: {marker_id[:8]}… Restart the app before verifying.")
            with probe_col2:
                if st.button("VERIFY AFTER RESTART", key="ng_verify_pg_probe"):
                    probe_ok, probe_message = ledger.verify_restart_probe(
                        st.session_state["ng_process_boot_id"]
                    )
                    if probe_ok:
                        st.success(probe_message)
                    else:
                        st.warning(probe_message)
        else:
            st.warning("Local SQLite journal only: Streamlit Cloud redeploys may erase this data. Configure PAPER_DATABASE_URL with managed PostgreSQL before relying on journal persistence.")
    except Exception as journal_error:
        st.error(f"Paper journal unavailable: {type(journal_error).__name__}: {journal_error}")
if active_section == "GUARDIAN":
    st.subheader("SYSTEM GUARDIAN")
    st.write("Safety policy: stale feed = no new entries; invalid bid/ask = no simulated fill; unresolved instrument = no subscription; no live broker order placement.")
    st.write("Stream status:", getattr(stream, "status", "DISCONNECTED") if stream else "DISCONNECTED")
    st.write("UTC now:", datetime.now(timezone.utc).isoformat())



if active_section == "VETERAN STRATEGIES":
    st.subheader("VETERAN STRATEGIES · BULLISH & BEARISH RESEARCH")
    st.caption("Publicly documented strategy archetypes translated into transparent rules. Research scanner only; no profitability promise or trade approval.")
    strategy_specs = [x for x in list_indexes() if x.code in st.session_state.ng_resolved]
    if not token or not strategy_specs:
        st.info("Load your protected Upstox token and resolve current NSE/BSE instruments to scan strategies.")
    else:
        strategy_labels = {x.display_name: x for x in strategy_specs}
        default_strategy = next((x.display_name for x in strategy_specs if x.code == "NIFTY50"), strategy_specs[0].display_name)
        sc1, sc2 = st.columns([2, 1])
        with sc1:
            strategy_name = st.selectbox("Index to scan", list(strategy_labels), index=list(strategy_labels).index(default_strategy), key="ng_veteran_index")
        with sc2:
            strategy_tf = st.selectbox("Strategy timeframe", ["3", "5", "15", "30", "60"], index=1, key="ng_veteran_tf")
        if st.button("SCAN BULLISH + BEARISH STRATEGIES", type="primary", key="ng_veteran_scan"):
            try:
                chosen = strategy_labels[strategy_name]
                with st.spinner("Loading verified Upstox candles and scoring strategy conditions…"):
                    raw_strategy, strategy_source = cached_chart_data(token, st.session_state.ng_resolved[chosen.code], strategy_tf)
                    st.session_state["ng_veteran_result"] = evaluate_veteran_strategies(raw_strategy)
                    st.session_state["ng_veteran_source"] = strategy_source
                    st.session_state["ng_veteran_instrument"] = strategy_name
            except Exception as strategy_error:
                st.session_state.pop("ng_veteran_result", None)
                st.error(f"Strategy scan unavailable: {type(strategy_error).__name__}: {strategy_error}")
        result = st.session_state.get("ng_veteran_result")
        if result:
            st.caption(f"Last scan: {st.session_state.get('ng_veteran_instrument', '—')} · source: {st.session_state.get('ng_veteran_source', '—')} · closed candle: {result.get('candle_time', '—')}")
            if result.get("status") != "RESEARCH ONLY":
                st.warning(result.get("message", "Insufficient data."))
            else:
                bullish_rows = [x for x in result["strategies"] if x["direction"] == "BULLISH"]
                bearish_rows = [x for x in result["strategies"] if x["direction"] == "BEARISH"]
                best_bull = max(bullish_rows, key=lambda x: x["score"])
                best_bear = max(bearish_rows, key=lambda x: x["score"])
                b1, b2, b3 = st.columns(3)
                b1.metric("Best bullish candidate", f"{best_bull['score']}/5", best_bull["signal"])
                b2.metric("Best bearish candidate", f"{best_bear['score']}/5", best_bear["signal"])
                b3.metric("Overall direction", result.get("direction", "WAIT"))
                st.dataframe(pd.DataFrame([{
                    "Strategy": x["strategy"], "Direction": x["direction"],
                    "Score": f"{x['score']}/5", "Status": x["signal"],
                    "Volume ratio": x["volume_ratio"], "Closed candle": x["candle_time"],
                } for x in result["strategies"]]), use_container_width=True, hide_index=True)
                for item in result["strategies"]:
                    with st.expander(f"{item['direction']} · {item['strategy']} · {item['score']}/5"):
                        st.write("Five checks (in order):", item["criteria"])
                        st.write("Signal:", item["signal"])
                st.info(result["message"])
                st.caption(result["methodology"])
        else:
            st.info("Choose an index and timeframe, then run the scan. No signal is generated until validated candles are available.")
    st.markdown("**Bullish playbooks:** trend pullback, VWAP reclaim, opening-range breakout, 20-candle range breakout.")
    st.markdown("**Bearish playbooks:** trend pullback, VWAP rejection, opening-range breakdown, 20-candle range breakdown.")
    st.markdown("Research notes and public sources: [VETERAN_STRATEGY_RESEARCH.md](https://github.com/cyrild27-cmd/nifty-smart-trading-dashboard/blob/next-gen-development/VETERAN_STRATEGY_RESEARCH.md).")
    st.warning("A 4/5 score is only a candidate screen. It is not a tested edge, CE/PE instruction, paper-trade approval, or live-order signal. A three-fold index walk-forward test is available in BACKTESTING, but it does not validate option premiums, spreads, Greeks, expiry decay or actual fills.")


if active_section == "BACKTESTING":
    st.subheader("HISTORICAL BACKTESTING · STRATEGY EVIDENCE")
    st.caption("Replay the seven bullish/bearish research strategies on historical Upstox index candles. Results are directional index-point proxies, not option or futures returns.")
    bt_specs = [x for x in list_indexes() if x.code in st.session_state.ng_resolved]
    if not token or not bt_specs:
        st.info("Load your protected Upstox token and refresh NSE/BSE instrument masters before backtesting.")
    else:
        bt_labels = {x.display_name: x for x in bt_specs}
        bt_default = next((x.display_name for x in bt_specs if x.code == "NIFTY50"), bt_specs[0].display_name)
        bt1, bt2, bt3 = st.columns([2, 1, 1])
        with bt1:
            bt_name = st.selectbox("Historical instrument", list(bt_labels), index=list(bt_labels).index(bt_default), key="ng_bt_index")
        with bt2:
            bt_tf = st.selectbox("Backtest timeframe", ["3", "5", "15", "30", "60"], index=1, key="ng_bt_tf")
        with bt3:
            bt_capital = st.number_input("Starting research capital (₹)", min_value=10000, max_value=10000000, value=100000, step=10000, key="ng_bt_capital")
        bt4, bt5, bt6 = st.columns(3)
        with bt4:
            bt_risk = st.number_input("Risk per trade (%)", min_value=0.1, max_value=2.0, value=0.5, step=0.1, key="ng_bt_risk")
        with bt5:
            bt_fee = st.number_input("Estimated fee per side (bps)", min_value=0.0, max_value=50.0, value=3.0, step=0.5, key="ng_bt_fee")
        with bt6:
            bt_slip = st.number_input("Estimated slippage per side (bps)", min_value=0.0, max_value=100.0, value=5.0, step=1.0, key="ng_bt_slippage")
        bt_rr = st.select_slider("Reward-to-risk target", options=[1.0, 1.5, 2.0, 2.5, 3.0, 4.0], value=3.0, key="ng_bt_rr")
        bt_spec = bt_labels[bt_name]
        bt_key = st.session_state.ng_resolved[bt_spec.code]
        if st.button("RUN THREE-FOLD WALK-FORWARD VALIDATION", key="ng_run_walk_forward"):
            try:
                with st.spinner("Running three chronological forward windows with fixed strategy rules…"):
                    wf_frame, wf_source = cached_chart_data(token, bt_key, bt_tf)
                    wf_result = validate_index_strategy_out_of_sample(wf_frame)
                    st.session_state["ng_walk_forward_result"] = wf_result
                    st.session_state["ng_walk_forward_source"] = wf_source
                    st.session_state["ng_walk_forward_label"] = f"{bt_name} · {bt_tf} min"
            except Exception as wf_error:
                st.session_state.pop("ng_walk_forward_result", None)
                st.error(f"Walk-forward validation failed safely: {type(wf_error).__name__}: {wf_error}")
        wf_result = st.session_state.get("ng_walk_forward_result")
        if wf_result:
            st.caption(
                f"Walk-forward dataset: {st.session_state.get('ng_walk_forward_label', '—')} · "
                f"source: {st.session_state.get('ng_walk_forward_source', '—')}"
            )
            wf_status = wf_result.get("status", "NOT RUN")
            if wf_status == "PASS":
                st.success("Walk-forward research thresholds passed. This is not option execution approval.")
            elif wf_status == "FAIL":
                st.error("Walk-forward research thresholds failed. Keep the strategy in research; do not loosen thresholds.")
            else:
                st.warning(wf_result.get("message", wf_status))
            if wf_result.get("folds"):
                st.dataframe(pd.DataFrame(wf_result["folds"]), use_container_width=True, hide_index=True)
            st.json({k: v for k, v in wf_result.items() if k != "folds"})
        if st.button("RUN HISTORICAL BACKTESTS", type="primary", key="ng_run_backtests"):
            try:
                with st.spinner("Downloading validated historical candles and replaying all seven strategies…"):
                    bt_frame, bt_source = cached_chart_data(token, bt_key, bt_tf)
                    bt_results = compare_veteran_strategies(
                        bt_frame, initial_cash=float(bt_capital), risk_pct=float(bt_risk),
                        fee_bps=float(bt_fee), slippage_bps=float(bt_slip), risk_reward=float(bt_rr))
                    bt_ids = [x["strategy_id"] for x in bt_results]
                    bt_detail = {
                        strategy_id: backtest_veteran_strategy(
                            bt_frame, strategy_id, initial_cash=float(bt_capital),
                            risk_pct=float(bt_risk), fee_bps=float(bt_fee),
                            slippage_bps=float(bt_slip), risk_reward=float(bt_rr))
                        for strategy_id in bt_ids
                    }
                    st.session_state["ng_bt_summary"] = bt_results
                    st.session_state["ng_bt_detail"] = bt_detail
                    st.session_state["ng_bt_source"] = bt_source
                    st.session_state["ng_bt_label"] = f"{bt_name} · {bt_tf} min"
            except Exception as bt_error:
                st.session_state.pop("ng_bt_summary", None)
                st.session_state.pop("ng_bt_detail", None)
                st.error(f"Backtest could not complete: {type(bt_error).__name__}: {bt_error}")
        bt_summary = st.session_state.get("ng_bt_summary")
        bt_detail = st.session_state.get("ng_bt_detail")
        if bt_summary and bt_detail:
            st.caption(f"Dataset: {st.session_state.get('ng_bt_label', '—')} · source: {st.session_state.get('ng_bt_source', '—')}")
            st.dataframe(pd.DataFrame([{
                "Strategy": x["strategy_id"], "Status": x["status"],
                "Trades": x.get("trades", 0), "Win rate %": x.get("win_rate_pct", 0),
                "Net P&L ₹ (proxy)": x.get("net_pnl", 0),
                "Profit factor": x.get("profit_factor", "—"),
                "Max drawdown %": x.get("max_drawdown_pct", 0),
                "Average trade ₹": x.get("average_trade", 0),
            } for x in bt_summary]), use_container_width=True, hide_index=True)
            bt_options = {x["strategy_id"]: x["strategy_id"] for x in bt_summary}
            bt_pick = st.selectbox("Inspect strategy equity and trades", list(bt_options), key="ng_bt_detail_pick")
            detail = bt_detail[bt_pick]
            metrics = detail.get("metrics", {})
            q1, q2, q3, q4 = st.columns(4)
            q1.metric("Net P&L (proxy)", f"₹{metrics.get('net_pnl', 0):,.2f}")
            q2.metric("Win rate", f"{metrics.get('win_rate_pct', 0):.1f}%")
            q3.metric("Profit factor", str(metrics.get("profit_factor", "—")))
            q4.metric("Maximum drawdown", f"{metrics.get('max_drawdown_pct', 0):.2f}%")
            curve = pd.DataFrame(detail.get("equity_curve", []))
            if not curve.empty:
                curve = curve.set_index("time")
                st.line_chart(curve[["equity"]], height=230)
            trades = pd.DataFrame(detail.get("trades", []))
            if not trades.empty:
                st.dataframe(trades, use_container_width=True, hide_index=True)
            else:
                st.info("No qualifying closed trades were produced by this strategy on the selected data.")
            st.warning(detail.get("message", "Research-only results."))
        else:
            st.info("Select instrument, timeframe and cost assumptions, then run all seven strategy replays.")
    st.warning("Backtests are historical directional index proxies. They do not model actual options/futures contracts, lot sizes, margin, option premium, IV/Greeks, expiry decay, taxes or broker-specific charges. Do not use these results as paper-trade approval.")
    st.markdown("Methodology and limitations: [BACKTESTING_GUIDE.md](https://github.com/cyrild27-cmd/nifty-smart-trading-dashboard/blob/next-gen-development/BACKTESTING_GUIDE.md).")
