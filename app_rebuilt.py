import streamlit as st
import pandas as pd
import numpy as np
import requests
import importlib
from streamlit_autorefresh import st_autorefresh
try:
    import plotly.graph_objects as go
except Exception:
    go = None
from datetime import date
from zoneinfo import ZoneInfo
from timestamp_utils import format_ist_timestamp, to_ist_timestamp

# =========================================================
# 1. PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="NIFTY Smart Trading Dashboard",
    page_icon="📈",
    layout="wide"
)

IST = ZoneInfo("Asia/Kolkata")

st.title("📈 NIFTY SMART TRADING DASHBOARD")

st.caption(
    "Advanced market intelligence | Upstox data | "
    "Read-only decision support | No live order placement"
)

# =========================================================
# 2. LOAD ENGINE MODULES
# =========================================================

def load_module(module_name):
    try:
        return importlib.import_module(module_name)
    except Exception as ex:
        st.error(f"Module {module_name} could not be loaded: {ex}")
        return None


market_data = load_module("market_data")
technical_engine = load_module("technical_analysis")
futures_engine = load_module("futures_engine")

options_engine = load_module("options_engine")
if options_engine is not None:
    try:
        options_engine = importlib.reload(options_engine)
        if not callable(
            getattr(options_engine, "fetch_option_lot_size", None)
        ):
            raise AttributeError(
                "fetch_option_lot_size is missing from "
                "the loaded options_engine.py."
            )
    except Exception as ex:
        st.error(
            "Options engine integrity check failed: "
            f"{ex}. Option-chain and paper-trading "
            "functions are disabled."
        )
        st.stop()

signal_engine = load_module("signal_engine")
risk_engine = load_module("risk_engine")
regime_engine = load_module("Market_Regime")
multi_engine = load_module("multi_timeframe_engine")
quality_engine = load_module("data_quality_engine")
audit_engine = load_module("automated_validation_engine")
paper_engine = load_module("Paper_trading")
backtest_engine = load_module("Backtesting_Engine")
journal_engine = load_module("trade_journal")
performance_engine = load_module("performance_engine")
news_engine = load_module("market_news")
institutional_flow_engine = load_module("institutional_flow_engine")

# Streamlit can keep Python modules cached across reruns. Explicitly reload
# these two engines so the dashboard uses the functions in the deployed
# branch rather than an older in-memory module version.
for _module_label, _module in (
    ("automated_validation_engine", audit_engine),
    ("market_news", news_engine),
):
    if _module is not None:
        try:
            _module = importlib.reload(_module)
            if _module_label == "automated_validation_engine":
                audit_engine = _module
            else:
                news_engine = _module
        except Exception as _reload_error:
            st.warning(
                f"{_module_label} reload failed "
                f"({_reload_error.__class__.__name__}); related checks "
                "will remain unavailable rather than using stale results."
            )
            if _module_label == "automated_validation_engine":
                audit_engine = None
            else:
                news_engine = None

combined_engine = load_module("combined_intelligence_engine")
trade_setup_engine = load_module("trade_setup_engine")
chart_engine = load_module("chart_engine")
intraday_signal_engine = load_module("intraday_signal_engine")

# Essential modules must be available before the dashboard can present
# combined intelligence. Optional research modules may be unavailable,
# but their status is made visible below.
CRITICAL_MODULES = {
    "market_data": market_data,
    "technical_analysis": technical_engine,
    "futures_engine": futures_engine,
    "options_engine": options_engine,
    "signal_engine": signal_engine,
    "risk_engine": risk_engine,
    "chart_engine": chart_engine,
}
OPTIONAL_MODULES = {
    "Market_Regime": regime_engine,
    "multi_timeframe_engine": multi_engine,
    "data_quality_engine": quality_engine,
    "automated_validation_engine": audit_engine,
    "Paper_trading": paper_engine,
    "Backtesting_Engine": backtest_engine,
    "trade_journal": journal_engine,
    "performance_engine": performance_engine,
    "market_news": news_engine,
    "institutional_flow_engine": institutional_flow_engine,
    "combined_intelligence_engine": combined_engine,
}

failed_critical = [name for name, module in CRITICAL_MODULES.items() if module is None]
if failed_critical:
    st.error(
        "SYSTEM INTEGRITY FAILURE — essential components are unavailable: "
        + ", ".join(failed_critical)
        + ". Trading intelligence is disabled until these components load correctly."
    )
    st.stop()

with st.expander("System integrity and module status", expanded=False):
    for module_name, module in {**CRITICAL_MODULES, **OPTIONAL_MODULES}.items():
        if module is None:
            st.warning(f"{module_name}: unavailable — related functionality may be disabled.")
        else:
            st.success(f"{module_name}: loaded")


# =========================================================
# 3. SESSION STATE
# =========================================================

defaults = {
    "market_data": {},
    "futures_data": {},
    "option_data": {},
    "last_fetch": {},
    "market_quotes": {},
    "intraday_data": {},
    "paper_trades": [],
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# =========================================================
# 4. SIDEBAR
# =========================================================

st.sidebar.title("Dashboard Controls")

try:
    saved_token = st.secrets.get("UPSTOX_ACCESS_TOKEN", "")
except Exception:
    saved_token = ""

if saved_token:
    token = saved_token
    st.sidebar.success("Upstox Analytics Token loaded securely.")
else:
    token = st.sidebar.text_input(
        "Upstox Access Token",
        type="password",
        help="Enter your token here. Never share it."
    )

st.sidebar.divider()

index_name = st.sidebar.selectbox(
    "Select Trading Index",
    ["NIFTY 50", "BANK NIFTY"]
)

st.sidebar.divider()

st.sidebar.subheader("Risk Controls")

risk_limit = st.sidebar.number_input(
    "Maximum Risk per Paper Trade (₹)",
    min_value=100,
    value=7500,
    step=100,
    help="Previously configured risk ceiling; editable. This is a limit, not a recommended amount or a guarantee of safety."
)

max_paper_quantity = st.sidebar.number_input(
    "Maximum Paper Quantity",
    min_value=1,
    value=1000,
    step=1,
    help="The engine calculates the actual quantity in complete verified option lots within the risk ceiling."
)

# These values are populated only from a fresh, verified option-chain quote.
entry = 0.0
stop = 0.0
target = 0.0
trade_side = "LONG"
quantity = 0

st.sidebar.divider()

st.sidebar.caption(
    "Data source: Upstox API"
)

st.sidebar.caption(
    "All trading signals are analytical outputs, "
    "not guaranteed predictions."
)


# =========================================================
# 5. COMMON FUNCTIONS
# =========================================================

INDEX_KEYS = {
    "NIFTY 50": "NSE_INDEX|Nifty 50",
    "BANK NIFTY": "NSE_INDEX|Nifty Bank"
}


def show_error(message):
    st.error(str(message))


def safe_number(value):
    try:
        value = float(value)
        if np.isfinite(value):
            return value
    except (TypeError, ValueError):
        pass
    return None


def show_metric(label, value, suffix=""):
    number = safe_number(value)

    if number is None:
        st.metric(label, "Unavailable")
    else:
        st.metric(
            label,
            f"{number:,.2f}{suffix}"
        )


def show_signed_metric(label, value, suffix=""):
    """Display a signed futures change; preserve unavailable values."""
    number = safe_number(value)
    if number is None:
        st.metric(label, "Unavailable")
    else:
        sign = "+" if number > 0 else ""
        st.metric(label, f"{sign}{number:,.2f}{suffix}")


def get_headers():
    return {
        "Accept": "application/json",
        "Authorization": f"Bearer {token}"
    }


def get_data():
    if not token:
        st.warning(
            "Enter your Upstox access token in the sidebar."
        )
        return

    if market_data is None:
        st.error("Market data module is unavailable.")
        return

    try:
        df = market_data.fetch_index_candles(
            token,
            index_name,
            interval=5,
            lookback_days=25
        )

        if df is None or df.empty:
            st.warning("No market data received.")
            return

        if technical_engine is not None:
            df = technical_engine.calculate_indicators(df)

        st.session_state["market_data"][index_name] = df

        # Separate one-minute feed for early-warning chart analysis. This is
        # candle polling, not a tick-by-tick WebSocket stream.
        try:
            intraday_df = market_data.fetch_index_candles(
                token, index_name, interval=1, lookback_days=5
            )
            if technical_engine is not None:
                intraday_df = technical_engine.calculate_indicators(intraday_df)
            st.session_state["intraday_data"][index_name] = intraday_df
        except Exception as intraday_error:
            st.session_state["intraday_data"][index_name] = pd.DataFrame()
            st.warning(
                "One-minute early-warning data unavailable: "
                f"{intraday_error}. Five-minute analysis remains available."
            )

        # Fetch an independent exchange quote snapshot as a cross-check.
        # A quote failure does not discard valid historical candles.
        try:
            quote_snapshot = market_data.fetch_full_market_quote(
                token, INDEX_KEYS[index_name]
            )
            st.session_state["market_quotes"][index_name] = quote_snapshot
        except Exception as quote_error:
            st.session_state["market_quotes"][index_name] = {
                "error": str(quote_error),
                "fetched_at_ist": pd.Timestamp.now(tz=IST).isoformat(),
            }

        st.session_state["last_fetch"][index_name] = (
            pd.Timestamp.now(tz=IST)
        )

        st.success(
            f"{index_name}: {len(df)} validated candles loaded."
        )

    except Exception as ex:
        show_error(f"Market data error: {ex}")


def get_latest(df, column):
    if df is None or df.empty or column not in df.columns:
        return None

    return safe_number(df.iloc[-1][column])
# =========================================================
# AUTOMATIC SUPPORTING-ENGINE REFRESH
# =========================================================

def _auto_due(key, seconds):
    """Rate-limit automatic API calls independently of Streamlit reruns."""
    last = st.session_state.setdefault("auto_engine_fetch_times", {}).get(key)
    now = pd.Timestamp.now(tz=IST)
    if last is None:
        return True
    try:
        previous = pd.Timestamp(last)
        if previous.tzinfo is None:
            previous = previous.tz_localize(IST)
        else:
            previous = previous.tz_convert(IST)
        return (now - previous).total_seconds() >= seconds
    except Exception:
        return True


def _mark_auto_fetched(key):
    st.session_state.setdefault("auto_engine_fetch_times", {})[key] = (
        pd.Timestamp.now(tz=IST).isoformat()
    )


def auto_fetch_supporting_engines():
    """Populate futures, options, FII/DII and news without manual fetch buttons."""
    if not token:
        return

    if futures_engine is not None and _auto_due("futures", 60):
        _mark_auto_fetched("futures")
        for future_index in ["NIFTY 50", "BANK NIFTY"]:
            try:
                st.session_state["futures_data"][future_index] = (
                    futures_engine.fetch_futures_analysis(
                        token, future_index, interval=5, lookback_days=25
                    )
                )
            except Exception as exc:
                st.session_state.setdefault("auto_engine_errors", {})[
                    "futures_" + future_index
                ] = str(exc)

    option_index_auto = st.session_state.get("options_index", index_name)
    if options_engine is not None:
        expiry_key = f"option_expiries_{option_index_auto}"
        expiry_list_auto = st.session_state.get(expiry_key, [])
        if not expiry_list_auto and _auto_due("expiries_" + option_index_auto, 300):
            _mark_auto_fetched("expiries_" + option_index_auto)
            try:
                expiry_dates = options_engine.fetch_option_expiries(
                    token, option_index_auto
                )
                expiry_list_auto = [value.isoformat() for value in expiry_dates]
                st.session_state[expiry_key] = expiry_list_auto
            except Exception as exc:
                st.session_state.setdefault("auto_engine_errors", {})[
                    "options_expiries"
                ] = str(exc)

        if expiry_list_auto and _auto_due("options_" + option_index_auto, 60):
            selected_expiry_auto = st.session_state.get(
                f"expiry_{option_index_auto}", expiry_list_auto[0]
            )
            if selected_expiry_auto not in expiry_list_auto:
                selected_expiry_auto = expiry_list_auto[0]
            _mark_auto_fetched("options_" + option_index_auto)
            try:
                option_result_auto = options_engine.fetch_complete_option_analysis(
                    token, option_index_auto, selected_expiry_auto
                )
                verified_lot_auto = options_engine.fetch_option_lot_size(
                    token, option_index_auto, selected_expiry_auto
                )
                option_frame_auto = option_result_auto["option_chain"].copy()
                display_frame_auto = option_frame_auto.rename(columns={
                    "strike": "Strike", "spot": "Spot",
                    "CE_LTP": "CE LTP", "PE_LTP": "PE LTP",
                    "CE_OI": "CE OI", "PE_OI": "PE OI",
                    "CE_Change_OI": "CE Change OI", "PE_Change_OI": "PE Change OI",
                    "CE_IV": "CE IV", "PE_IV": "PE IV",
                    "CE_Delta": "CE Delta", "PE_Delta": "PE Delta",
                })
                st.session_state["option_data"][option_index_auto] = {
                    "data": display_frame_auto,
                    "option_chain": option_frame_auto,
                    "intelligence": option_result_auto["intelligence"],
                    "expiry": selected_expiry_auto,
                    "lot_size": verified_lot_auto,
                    "fetched_at": pd.Timestamp.now(tz=IST).isoformat(),
                }
                st.session_state.setdefault("auto_engine_errors", {}).pop(
                    "options_chain", None
                )
            except Exception as exc:
                st.session_state.setdefault("auto_engine_errors", {})[
                    "options_chain"
                ] = str(exc)

    # Official FII/DII aggregates are daily publications, not live intraday flow.
    today_key = pd.Timestamp.now(tz=IST).strftime("%Y-%m-%d")
    if institutional_flow_engine is not None and st.session_state.get(
        "institutional_flow_auto_date"
    ) != today_key:
        try:
            st.session_state["institutional_flow_result"] = (
                institutional_flow_engine.fetch_institutional_flows(
                    token, lookback_days=30
                )
            )
            st.session_state["institutional_flow_auto_date"] = today_key
        except Exception as exc:
            st.session_state.setdefault("auto_engine_errors", {})[
                "institutional_flow"
            ] = str(exc)

    if news_engine is not None and _auto_due("news", 300):
        _mark_auto_fetched("news")
        try:
            st.session_state["market_news_items"] = news_engine.fetch_market_news(
                max_items=24
            )
            st.session_state["market_news_refreshed"] = pd.Timestamp.now(
                tz=IST
            ).strftime("%d %b %Y, %I:%M:%S %p IST")
            st.session_state["market_news_fetch_attempted"] = True
        except Exception as exc:
            st.session_state.setdefault("auto_engine_errors", {})[
                "news"
            ] = str(exc)


def auto_monitor_open_paper_trades():
    """Mark option positions and simulate stop/target exits from fresh exchange quotes."""
    if not token or paper_engine is None or journal_engine is None:
        return
    try:
        open_trades = journal_engine.get_open_trades()
    except Exception as exc:
        st.session_state.setdefault("auto_engine_errors", {})["paper_journal"] = str(exc)
        return

    marks = st.session_state.setdefault("paper_trade_marks", {})
    for trade in open_trades:
        instrument_key = str(trade.get("symbol", "")).strip()
        if not instrument_key:
            continue
        try:
            quote = market_data.fetch_full_market_quote(token, instrument_key)
            # A long option is liquidated at the bid, not at the last traded price.
            ltp = safe_number(quote.get("bid_price"))
            if ltp is None or ltp <= 0:
                raise RuntimeError("Fresh option best-bid quote unavailable; live P&L and stop/target checks paused.")
            provider_stamp = quote.get("timestamp")
            if provider_stamp is None:
                raise RuntimeError("Exchange quote timestamp missing; stop/target monitoring paused.")
            if isinstance(provider_stamp, (int, float)):
                stamp_unit = "ms" if float(provider_stamp) > 1e11 else "s"
                provider_time = pd.to_datetime(provider_stamp, unit=stamp_unit, utc=True)
            else:
                provider_time = pd.to_datetime(provider_stamp, utc=True, errors="coerce")
            if pd.isna(provider_time):
                raise RuntimeError("Exchange quote timestamp could not be verified.")
            provider_time = provider_time.tz_convert(IST)
            quote_age = (pd.Timestamp.now(tz=IST) - provider_time).total_seconds()
            if quote_age < -10 or quote_age > 90:
                raise RuntimeError(f"Exchange quote is stale ({quote_age:.0f}s old); stop/target monitoring paused.")
            marks[trade["trade_id"]] = {
                "ltp": ltp,
                "fetched_at": quote.get("fetched_at_ist"),
                "provider_timestamp": provider_time.isoformat(),
                "mark": paper_engine.mark_to_market(trade, ltp),
            }
            exit_status = paper_engine.check_trade_exit(trade, ltp)
            if exit_status in ("STOP_LOSS_HIT", "TARGET_HIT"):
                closed = paper_engine.close_paper_trade(trade, ltp, exit_reason=exit_status)
                journal_engine.save_trade(closed)
                marks.pop(trade["trade_id"], None)
                st.session_state.setdefault("paper_auto_exits", []).append({
                    "trade_id": trade["trade_id"],
                    "reason": exit_status,
                    "exit_price": ltp,
                    "time": pd.Timestamp.now(tz=IST).isoformat(),
                })
                if len(st.session_state["paper_auto_exits"]) > 20:
                    st.session_state["paper_auto_exits"] = st.session_state["paper_auto_exits"][-20:]
        except Exception as exc:
            st.session_state.setdefault("auto_engine_errors", {})[
                "paper_quote_" + str(trade.get("trade_id"))
            ] = str(exc)


# =========================================================
# AUTOMATIC INDEX DATA REFRESH
# =========================================================

now_ist = pd.Timestamp.now(tz=IST)
current_minutes = now_ist.hour * 60 + now_ist.minute

market_session_open = (
    now_ist.weekday() < 5
    and 555 <= current_minutes <= 930
)

if "last_auto_refresh_count" not in st.session_state:
    st.session_state["last_auto_refresh_count"] = {}
if "initial_market_fetch_attempted" not in st.session_state:
    st.session_state["initial_market_fetch_attempted"] = {}

# First load: populate all available engines, including outside market hours.
if token and not st.session_state["initial_market_fetch_attempted"].get(index_name, False):
    st.session_state["initial_market_fetch_attempted"][index_name] = True
    cached_df = st.session_state["market_data"].get(index_name)
    if cached_df is None or cached_df.empty:
        get_data()
    auto_fetch_supporting_engines()
    if market_session_open:
        auto_monitor_open_paper_trades()

if market_session_open and token:
    auto_refresh_count = st_autorefresh(
        interval=15_000,
        key=f"index_auto_refresh_{index_name}"
    )

    previous_count = st.session_state["last_auto_refresh_count"].get(index_name)
    if previous_count != auto_refresh_count:
        st.session_state["last_auto_refresh_count"][index_name] = auto_refresh_count

        # Quote snapshots refresh more frequently than completed OHLC candles.
        if _auto_due("quote_" + index_name, 15):
            _mark_auto_fetched("quote_" + index_name)
            try:
                st.session_state.setdefault("market_quotes", {})[index_name] = (
                    market_data.fetch_full_market_quote(
                        token, INDEX_KEYS[index_name]
                    )
                )
            except Exception as quote_error:
                st.session_state.setdefault("auto_engine_errors", {})[
                    "quote_" + index_name
                ] = str(quote_error)

        # Candles, futures and option-chain data refresh at a controlled cadence.
        if _auto_due("candles_" + index_name, 60):
            _mark_auto_fetched("candles_" + index_name)
            get_data()
        auto_fetch_supporting_engines()
        auto_monitor_open_paper_trades()

    st.caption("Upstox quote snapshots refresh about every 15 seconds; completed candles and derivative engines refresh about every 60 seconds. This is polling, not tick-by-tick WebSocket data.")
else:
    st.caption("Automatic refresh is paused outside scheduled market hours. On first load, the latest available data is fetched once.")

# =========================================================
# 6. MARKET OVERVIEW
# =========================================================

auto_engine_errors = st.session_state.get("auto_engine_errors", {})
if auto_engine_errors:
    with st.expander("Automatic data-feed issues", expanded=True):
        st.warning("One or more automatic sources did not refresh successfully. Failed sources are not treated as current.")
        for source_name, source_error in auto_engine_errors.items():
            st.write(f"**{source_name}:** {source_error}")

st.header("1. Market Overview")

if st.button(
    f"Fetch {index_name} Market Data",
    type="primary",
    use_container_width=True
):
    get_data()

df = st.session_state["market_data"].get(index_name)

if df is not None and not df.empty:

    latest = df.iloc[-1]
    quote_snapshot = st.session_state.get("market_quotes", {}).get(index_name, {})
    quote_price = safe_number(quote_snapshot.get("last_price")) if isinstance(quote_snapshot, dict) else None

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        st.metric("Latest Price", f"{quote_price:,.2f}" if quote_price is not None else (f"{safe_number(latest.get('close')):,.2f}" if safe_number(latest.get("close")) is not None else "Unavailable"))
        st.caption("Upstox quote snapshot" if quote_price is not None else "Latest validated candle close")

    with col2:
        index_volume = safe_number(quote_snapshot.get("volume")) if isinstance(quote_snapshot, dict) else None
        if index_volume is None or index_volume <= 0:
            st.metric("Index Volume", "Not supplied")
        else:
            st.metric("Index Volume", f"{index_volume:,.0f}")

    with col3:
        show_metric("RSI 14", latest.get("rsi14"))

    with col4:
        show_metric("Index VWAP", latest.get("vwap"))

    if "time" in df.columns:
        st.caption(f"Latest candle: {format_ist_timestamp(latest['time'])}")
    if quote_snapshot:
        if quote_snapshot.get("error"):
            st.caption(f"Quote snapshot unavailable: {quote_snapshot['error']}")
        else:
            st.caption(
                f"Quote source: {quote_snapshot.get('source', 'Upstox')} | "
                f"Provider timestamp: {quote_snapshot.get('timestamp', 'Not supplied')} | "
                f"Last trade time: {format_ist_timestamp(quote_snapshot.get('last_trade_time'))} | "
                f"Fetched: {quote_snapshot.get('fetched_at_ist', 'Unknown')}"
            )
    diagnostics = df.attrs.get("diagnostics", {}) if hasattr(df, "attrs") else {}
    if diagnostics:
        st.caption(
            "Candle validation: "
            f"{diagnostics.get('usable_rows', len(df))} usable rows; "
            f"{diagnostics.get('invalid_ohlc_rows', 0)} invalid OHLC rows; "
            f"{diagnostics.get('duplicate_timestamps_removed', 0)} duplicate timestamps removed."
        )

else:
    st.info(
        "Fetch market data to begin the analysis."
    )


# =========================================================
# 7. TECHNICAL ANALYSIS
# =========================================================

st.header("2. Technical Analysis")

if df is not None and not df.empty:

    indicator_columns = [
        col for col in [
            "ema9",
            "ema20",
            "ema50",
            "ema200",
            "vwap",
            "supertrend"
        ]
        if col in df.columns
    ]

    if indicator_columns:

        chart_interval = st.selectbox(
            "Chart timeframe", ["1 minute", "5 minutes", "15 minutes", "30 minutes", "Daily"],
            key=f"chart_interval_{index_name}"
        )
        chart_df = (
            st.session_state.get("intraday_data", {}).get(index_name, pd.DataFrame()).copy()
            if chart_interval == "1 minute"
            else df.copy()
        )
        using_one_minute = chart_interval == "1 minute" and not chart_df.empty
        chart_title_interval = chart_interval
        if chart_interval == "1 minute" and chart_df.empty:
            st.warning("One-minute candles are unavailable; displaying the five-minute chart instead.")
            chart_df = df.copy()
            chart_title_interval = "5 minutes (fallback)"
        if "time" in chart_df.columns:
            chart_df["time"] = pd.to_datetime(chart_df["time"], errors="coerce")
            chart_df = chart_df.dropna(subset=["time"]).sort_values("time")
        if chart_interval not in {"1 minute", "5 minutes"} and not chart_df.empty:
            rule = {"15 minutes": "15min", "30 minutes": "30min", "Daily": "1D"}[chart_interval]
            indexed = chart_df.set_index("time")
            agg = {c: method for c, method in {
                "open": "first", "high": "max", "low": "min", "close": "last",
                "volume": "sum", "oi": "last"
            }.items() if c in indexed.columns}
            chart_df = indexed.resample(rule).agg(agg).dropna(subset=["close"]).reset_index()
            if technical_engine is not None and not chart_df.empty:
                try:
                    chart_df = technical_engine.calculate_indicators(chart_df)
                except Exception:
                    pass
        st.subheader(f"{index_name} Price Chart — {chart_title_interval}")
        candle_count = st.selectbox(
            "Candles displayed (smaller number is clearer on mobile)",
            [30, 40, 60, 80],
            index=1,
            key=f"chart_candle_count_{index_name}_{chart_interval}"
        )

        if chart_engine is not None and go is not None:
            try:
                fig, chart_check = chart_engine.build_candlestick_figure(
                    chart_df,
                    title=f"{index_name} — {chart_title_interval}",
                    max_candles=candle_count
                )
                # A quote snapshot may be recent while its last actual trade is old.
                # Only plot LTP when last_trade_time itself is recent; otherwise it
                # can stretch the y-axis and visually flatten all candle movement.
                live_quote = st.session_state.get("market_quotes", {}).get(index_name, {})
                live_ltp = safe_number(live_quote.get("last_price")) if isinstance(live_quote, dict) else None
                quote_trade_time = to_ist_timestamp(live_quote.get("last_trade_time")) if isinstance(live_quote, dict) else pd.NaT
                now_ist = pd.Timestamp.now(tz=IST)
                quote_age_seconds = (
                    (now_ist - quote_trade_time).total_seconds()
                    if not pd.isna(quote_trade_time) else None
                )
                quote_is_fresh = (
                    quote_age_seconds is not None
                    and -10 <= quote_age_seconds <= 180
                )
                if live_ltp is not None and live_ltp > 0 and quote_is_fresh:
                    fig.add_hline(
                        y=live_ltp,
                        line_dash="dot",
                        line_width=2,
                        annotation_text=f"FRESH UPSTOX LTP {live_ltp:,.2f}",
                        annotation_position="top right"
                    )
                elif live_ltp is not None:
                    st.warning(
                        "Upstox last traded price is stale or its trade time is unavailable; "
                        "the old quote line is hidden so it cannot distort the candle chart."
                    )

                one_minute_is_fresh = False
                one_minute_age_seconds = None
                if using_one_minute and not chart_df.empty:
                    latest_candle_time = to_ist_timestamp(chart_df["time"].iloc[-1])
                    if not pd.isna(latest_candle_time):
                        one_minute_age_seconds = (now_ist - latest_candle_time).total_seconds()
                        one_minute_is_fresh = -10 <= one_minute_age_seconds <= 180

                if using_one_minute and intraday_signal_engine is not None and one_minute_is_fresh:
                    intraday_result = intraday_signal_engine.analyse_intraday(chart_df)
                    signal_frame = intraday_result.get("frame", pd.DataFrame())
                    if not signal_frame.empty and "early_signal" in signal_frame:
                        # Align signal labels to the exact candles retained by the
                        # chart renderer. Raw row positions can shift when invalid or
                        # duplicate OHLC rows are removed, making labels appear mid-trend.
                        visible_signals, _ = chart_engine.prepare_chart_data(
                            signal_frame, max_candles=candle_count
                        )
                        if "early_signal" in visible_signals.columns:
                            signal_values = visible_signals["early_signal"].astype(str)
                            event_rows = []
                            previous_signal = "WAIT"
                            for signal_pos, signal_name in enumerate(signal_values):
                                is_event = signal_name.startswith(("PREPARE", "WATCH BUY", "FAILED"))
                                if is_event and signal_name != previous_signal:
                                    candle = visible_signals.iloc[signal_pos]
                                    is_bullish = signal_name in ("PREPARE CE", "WATCH BUY CE", "FAILED BREAKOUT")
                                    label = {
                                        "PREPARE CE": "EARLY CE",
                                        "PREPARE PE": "EARLY PE",
                                        "WATCH BUY CE": "BREAKOUT CE",
                                        "WATCH BUY PE": "BREAKDOWN PE",
                                        "FAILED BREAKOUT": "FAILED UP",
                                        "FAILED BREAKDOWN": "FAILED DOWN",
                                    }.get(signal_name, signal_name)
                                    event_rows.append({
                                        "x": signal_pos,
                                        "y": float(candle["high"] if is_bullish else candle["low"]),
                                        "label": label,
                                        "side": "top" if is_bullish else "bottom",
                                        "hover": (
                                            f"{signal_name} | {candle['time']} | "
                                            f"Close {float(candle['close']):.2f}"
                                        ),
                                    })
                                previous_signal = signal_name

                            if event_rows:
                                chart_engine.add_candle_signal_labels(fig, event_rows, max_labels=3)
                    if intraday_result.get("signal") == "PREPARE PE":
                        st.warning("EARLY WARNING: bearish momentum is approaching support — prepare to watch PE; breakdown is not confirmed.")
                    elif intraday_result.get("signal") == "PREPARE CE":
                        st.success("EARLY WARNING: bullish momentum is approaching resistance — prepare to watch CE; breakout is not confirmed.")
                    elif intraday_result.get("signal") == "WATCH BUY PE":
                        st.warning("EARLY WARNING: possible PE breakout — verify option spread and all paper-trade gates before entry.")
                    elif intraday_result.get("signal") == "WATCH BUY CE":
                        st.success("EARLY WARNING: possible CE breakout — verify option spread and all paper-trade gates before entry.")
                    elif str(intraday_result.get("signal", "")).startswith("FAILED"):
                        st.warning("FAILED BREAKOUT WARNING: avoid treating this move as a confirmed entry.")
                    else:
                        st.info("One-minute early warning: " + str(intraday_result.get("reason", "WAIT")))
                    if intraday_result.get("volume_ratio") is None:
                        st.caption("Index volume confirmation unavailable from this candle feed; no volume value is being invented.")
                    else:
                        st.caption(f"Last completed signal-bar volume / prior average: {intraday_result['volume_ratio']:.2f}x")
                elif using_one_minute and intraday_signal_engine is not None:
                    age_minutes = (
                        one_minute_age_seconds / 60
                        if one_minute_age_seconds is not None else None
                    )
                    age_text = f"{age_minutes:.0f} minutes old" if age_minutes is not None else "timestamp unavailable"
                    st.warning(
                        f"Early warnings paused: the latest one-minute candle is {age_text}. "
                        "No current BUY/SELL direction is being issued from stale candles."
                    )
                st.plotly_chart(
                    fig,
                    use_container_width=True,
                    config={"responsive": True, "displaylogo": False, "scrollZoom": True}
                )
                quote_time = live_quote.get("fetched_at_ist") if isinstance(live_quote, dict) else None
                if quote_time:
                    st.caption(f"Upstox quote snapshot fetched: {format_ist_timestamp(quote_time)}")
                if isinstance(live_quote, dict) and live_quote.get("last_trade_time") is not None:
                    st.caption(f"Exchange last trade time: {format_ist_timestamp(live_quote.get('last_trade_time'))}")
                st.caption(
                    "Upstox OHLC candles refreshed by polling; the dotted line is the latest quote snapshot, not a completed candle. "
                    "This is not a tick-by-tick WebSocket stream. "
                    f"Chart check: {chart_check['valid_rows']} valid candles; "
                    f"{chart_check['nonzero_bodies']} have visible open-close movement."
                )
                if chart_check["invalid_rows"]:
                    st.warning(
                        f"{chart_check['invalid_rows']} rows were excluded from the chart "
                        "because their time or OHLC values failed validation."
                    )
                if chart_check["valid_rows"] and chart_check["nonzero_bodies"] == 0:
                    st.warning(
                        "All displayed candles have identical Open and Close values. "
                        "The thin appearance comes from the supplied OHLC data, not chart styling."
                    )
                elif chart_check["valid_rows"] and chart_check["body_percent"] < 20:
                    st.info(
                        "Many candles have very small or zero bodies. The chart preserves "
                        "actual OHLC values rather than artificially enlarging candle bodies."
                    )
            except Exception as chart_error:
                st.error(f"Candlestick chart could not be built: {chart_error}")
        else:
            st.error("The candlestick chart module or Plotly is unavailable. Check chart_engine.py and requirements.txt.")

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        show_metric("EMA 9", get_latest(df, "ema9"))

    with col2:
        show_metric("EMA 20", get_latest(df, "ema20"))

    with col3:
        show_metric("EMA 50", get_latest(df, "ema50"))

    with col4:
        show_metric("EMA 200", get_latest(df, "ema200"))

    col1, col2, col3 = st.columns(3)

    with col1:
        show_metric("RSI", get_latest(df, "rsi14"))

    with col2:
        show_metric("MACD", get_latest(df, "macd"))

    with col3:
        show_metric("ATR", get_latest(df, "atr14"))

    st.subheader("Latest Technical Data")

    st.dataframe(
        df.tail(15),
        use_container_width=True,
        hide_index=True
    )

else:
    st.info("Technical analysis awaits market data.")


# =========================================================
# 8. FUTURES INTELLIGENCE
# =========================================================

st.header("3. Futures Intelligence")

if st.button(
    "Fetch NIFTY and BANK NIFTY Futures",
    use_container_width=True
):

    if not token:
        st.warning("Enter your Upstox token first.")

    elif futures_engine is None:
        st.error("Futures engine is unavailable.")

    else:

        for name in ["NIFTY 50", "BANK NIFTY"]:

            try:
                result = futures_engine.fetch_futures_analysis(
                    token,
                    name,
                    interval=5,
                    lookback_days=25
                )

                st.session_state["futures_data"][name] = result

            except Exception as ex:
                st.error(f"{name} futures error: {ex}")


futures_data = st.session_state["futures_data"]

if futures_data:

    for name, result in futures_data.items():

        st.subheader(f"{name} Futures")

        if not isinstance(result, dict):
            st.warning("Unexpected futures result format.")
            continue

        if result.get("trading_symbol"):
            st.caption(
                f"Contract: {result.get('trading_symbol')} | Expiry: "
                f"{result.get('expiry', 'Unavailable')}"
            )

        analysis = result.get("analysis", result)

        if not isinstance(analysis, dict):
            analysis = result

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            show_metric(
                "Futures Price",
                analysis.get("price")
            )

        with col2:
            show_metric(
                "VWAP",
                analysis.get("vwap")
            )

        with col3:
            show_metric(
                "Volume",
                analysis.get("volume")
            )

        with col4:
            show_metric(
                "Open Interest",
                analysis.get("oi")
            )

        # Display the underlying changes used by the futures positioning label.
        change_col1, change_col2, change_col3, change_col4 = st.columns(4)

        with change_col1:
            show_signed_metric(
                "Price Change",
                analysis.get("price_change"),
                suffix=" pts"
            )

        with change_col2:
            show_signed_metric(
                "Price Change %",
                analysis.get("price_change_percent"),
                suffix="%"
            )

        with change_col3:
            show_signed_metric(
                "OI Change",
                analysis.get("oi_change"),
                suffix=" contracts"
            )

        with change_col4:
            show_signed_metric(
                "OI Change %",
                analysis.get("oi_change_percent"),
                suffix="%"
            )

        signal = analysis.get(
            "market_signal",
            analysis.get("signal", "Signal unavailable")
        )

        st.info(str(signal))

        chart = result.get(
            "candles",
            result.get("data", analysis.get("data"))
        )

        if isinstance(chart, pd.DataFrame) and not chart.empty:

            if "time" in chart.columns:
                chart = chart.set_index("time")

            columns = [
                c for c in ["close", "vwap"]
                if c in chart.columns
            ]

            if columns:
                if go is not None and all(c in chart.columns for c in ["open", "high", "low", "close"]):
                    chart_plot = chart.reset_index() if chart.index.name == "time" else chart.copy()
                    time_col = "time" if "time" in chart_plot.columns else chart_plot.columns[0]
                    fig = go.Figure(data=[go.Candlestick(x=chart_plot[time_col], open=chart_plot["open"],
                        high=chart_plot["high"], low=chart_plot["low"], close=chart_plot["close"], name="Futures")])
                    fig.update_layout(height=360, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=25, b=10))
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.line_chart(chart[columns])

else:
    st.info("Fetch futures data to view futures intelligence.")


# =========================================================
# 9. INSTITUTIONAL FLOW CONTEXT
# =========================================================

st.header("3A. Institutional Flow — FII / DII")
st.caption(
    "Daily published institutional activity. These figures are contextual only; "
    "they are not live intraday order flow and cannot identify who is buying each minute."
)
if institutional_flow_engine is None:
    st.warning("Institutional-flow module is unavailable.")
else:
    if st.button("Fetch Daily FII / DII Activity", use_container_width=True):
        if not token:
            st.warning("Enter your Upstox token first.")
        else:
            try:
                with st.spinner("Fetching daily institutional activity..."):
                    st.session_state["institutional_flow_result"] = (
                        institutional_flow_engine.fetch_institutional_flows(token, lookback_days=30)
                    )
            except Exception as flow_error:
                st.session_state["institutional_flow_result"] = None
                st.warning(f"FII / DII activity unavailable: {flow_error}")
    flow_result = st.session_state.get("institutional_flow_result")
    if isinstance(flow_result, dict):
        flow_df = flow_result.get("data")
        if isinstance(flow_df, pd.DataFrame) and not flow_df.empty:
            st.dataframe(flow_df, use_container_width=True, hide_index=True)
            st.caption(
                f"Source: {flow_result.get('source')} | "
                f"Fetched: {format_ist_timestamp(flow_result.get('fetched_at_ist'))}. "
                + flow_result.get("disclaimer", "")
            )
        else:
            st.info("No FII / DII records were returned for the selected lookback.")
    else:
        st.info("Waiting for the automatic daily FII / DII feed. These are published daily aggregates, not live intraday flows.")


# =========================================================
# 9. OPTIONS CHAIN
# =========================================================

st.header("4. Options Chain Intelligence")

option_index = st.selectbox(
    "Options Index",
    ["NIFTY 50", "BANK NIFTY"],
    key="options_index"
)

# Fetch for the currently selected options index automatically. The engine
# caches results and rate-limits requests; no manual fetch button is required.
if token:
    auto_fetch_supporting_engines()

expiry_list = st.session_state.get(f"option_expiries_{option_index}", [])
if not expiry_list and token:
    st.warning(
        "Option expiries are not yet available. Check the automatic feed issue above; "
        "the dashboard will retry on its next refresh."
    )

if expiry_list:
    default_expiry = st.session_state.get(f"expiry_{option_index}", expiry_list[0])
    if default_expiry not in expiry_list:
        default_expiry = expiry_list[0]
    selected_expiry = st.selectbox(
        "Select Expiry",
        expiry_list,
        index=expiry_list.index(default_expiry),
        key=f"expiry_{option_index}"
    )

    stored_chain = st.session_state.get("option_data", {}).get(option_index)
    if isinstance(stored_chain, dict) and stored_chain.get("expiry") == selected_expiry:
        option_df = stored_chain.get("data")
        intelligence = stored_chain.get("intelligence", {})
        if isinstance(option_df, pd.DataFrame) and not option_df.empty:
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                show_metric("Potential Support", intelligence.get("potential_support"))
            with col2:
                show_metric("Potential Resistance", intelligence.get("potential_resistance"))
            with col3:
                show_metric("Aggregate PCR", intelligence.get("aggregate_pcr"))
            with col4:
                show_metric("Maximum Pain", intelligence.get("max_pain"))
            st.subheader("Complete Option Chain")
            st.dataframe(option_df, use_container_width=True, hide_index=True)
            st.caption(
                "Automatically fetched from Upstox. Last successful fetch: "
                + format_ist_timestamp(stored_chain.get("fetched_at"))
            )
            st.download_button(
                "Download Option Chain CSV",
                option_df.to_csv(index=False),
                f"{option_index.replace(' ', '_')}_options.csv",
                mime="text/csv"
            )
        else:
            st.warning("Option-chain data is cached but contains no displayable rows.")
    else:
        st.info("Waiting for the selected expiry's option chain to load automatically.")
else:
    st.info("Waiting for Upstox expiry data.")

st.header("5. Market News & Global Events")
st.caption("Publisher-attributed headlines from Google News RSS search. Headlines are not trading signals; verify the original source.")
if "market_news_items" not in st.session_state:
    st.session_state["market_news_items"] = []
if "market_news_fetch_attempted" not in st.session_state:
    st.session_state["market_news_fetch_attempted"] = False

refresh_news_clicked = st.button("Refresh Market News", use_container_width=True)
if news_engine is None:
    st.warning("News feed module is unavailable.")
elif refresh_news_clicked or not st.session_state["market_news_fetch_attempted"]:
    with st.spinner("Fetching recent market headlines..."):
        try:
            st.session_state["market_news_items"] = news_engine.fetch_market_news(max_items=24)
            st.session_state["market_news_refreshed"] = pd.Timestamp.now(tz=IST).strftime("%d %b %Y, %I:%M:%S %p IST")
        except Exception as news_error:
            st.warning(f"Market news could not be refreshed: {news_error}")
        finally:
            st.session_state["market_news_fetch_attempted"] = True

news_items = st.session_state.get("market_news_items", [])
if news_items:
    if st.session_state.get("market_news_refreshed"):
        st.caption(f"Last refreshed: {st.session_state['market_news_refreshed']}")
    news_impacts = [
        news_engine.assess_market_impact(item.get("headline", ""))
        for item in news_items
    ] if news_engine is not None else []
    positive = sum(1 for item in news_impacts if item.get("impact") == "POSITIVE" and item.get("confidence") in {"MEDIUM", "HIGH"})
    negative = sum(1 for item in news_impacts if item.get("impact") == "NEGATIVE" and item.get("confidence") in {"MEDIUM", "HIGH"})
    uncertain = len(news_impacts) - positive - negative
    if positive and negative:
        news_conclusion = "MIXED — positive and negative context are both present."
    elif positive:
        news_conclusion = "LEANING POSITIVE — headline heuristics only; confirm against price action."
    elif negative:
        news_conclusion = "LEANING NEGATIVE — headline heuristics only; confirm against price action."
    else:
        news_conclusion = "NO CLEAR NEWS DIRECTION — available headlines are uncertain or low-confidence."
    st.info(f"News summary: {news_conclusion} ({positive} positive, {negative} negative, {uncertain} uncertain/low-confidence). News does not generate a trade signal.")
    for item in news_items:
        headline = item.get("headline", "Headline unavailable")
        st.markdown(f"**{headline}**")
        st.caption(f"{item.get('category', 'Market news')} | {item.get('publisher', 'Publisher not identified')} | {item.get('published', 'Time unavailable')}")
        if news_engine is not None and callable(getattr(news_engine, "assess_market_impact", None)):
            impact = news_engine.assess_market_impact(headline)
            st.write(f"**Possible market context: {impact['impact']}** | Confidence: {impact['confidence']}")
            st.caption(impact["likely_effect"])
            st.caption(impact["disclaimer"])
        else:
            st.caption("Market-impact assessment unavailable; headline is informational only.")
        st.markdown(f"[Read original report]({item.get('link', '#')})")
        st.divider()
else:
    st.info("No recent headlines are available. Use Refresh Market News to try again.")


# =========================================================
# 11. MARKET REGIME
# =========================================================

st.header("6. Market Regime Detection")
regime_result = None
if df is not None and not df.empty:

    if regime_engine is not None:

        try:

            regime_result = regime_engine.detect_market_regime(df)
            regime = regime_result.get("analysis", {})
            st.subheader(regime.get("regime", "REGIME UNAVAILABLE"))
            st.write(
                f"Direction: {regime.get('direction', 'UNKNOWN')} | "
                f"Trend strength: {regime.get('trend_strength', 'UNKNOWN')} | "
                f"Volatility: {regime.get('volatility', 'UNKNOWN')} | "
                f"Confidence: {regime.get('confidence', 'UNKNOWN')}"
            )
            if regime.get("reasons"):
                for reason in regime["reasons"]:
                    st.write(f"• {reason}")
            st.json(regime.get("indicators", {}))

        except Exception as ex:
            st.warning(
                f"Market regime analysis unavailable: {ex}"
            )

    else:
        st.info("Market regime module is not loaded.")

else:
    st.info("Fetch market data first.")


# =========================================================
# 11. MULTI-TIMEFRAME ANALYSIS
# =========================================================

st.header("7. Multi-Timeframe Confirmation")
mtf_result = None
if df is not None and not df.empty:

    if multi_engine is not None:

        try:
            mtf_result = multi_engine.analyse_multi_timeframe(df)
            combined = mtf_result.get("combined", {})
            st.subheader(combined.get("overall_signal", "Unavailable"))
            st.write(
                f"Bullish timeframes: {combined.get('bullish_timeframes', 0)} | "
                f"Bearish timeframes: {combined.get('bearish_timeframes', 0)} | "
                f"Valid timeframes: {combined.get('valid_timeframes', 0)}"
            )
            mtf_rows = []
            for timeframe, item in mtf_result.get("timeframes", {}).items():
                mtf_rows.append({
                    "Timeframe": timeframe,
                    "Signal": item.get("signal"),
                    "Bullish score": item.get("bullish_score"),
                    "Bearish score": item.get("bearish_score"),
                    "Candles": item.get("candles")
                })
            if mtf_rows:
                st.dataframe(pd.DataFrame(mtf_rows), use_container_width=True, hide_index=True)
        except Exception as ex:
            st.warning(f"Multi-timeframe analysis unavailable: {ex}")

    else:
        st.warning("Multi-timeframe module unavailable.")

else:
    st.info("Fetch market data first.")





# =========================================================
# 12. SEVEN-ENGINE COMBINED INTELLIGENCE
# =========================================================

st.header("8. Seven-Engine Combined Intelligence")
active_lot_size = None
active_setup = {"available": False, "message": "Fetch fresh option-chain data and market data to calculate a setup."}
if df is not None and not df.empty:

    if combined_engine is None:
        st.error("Central Combined Intelligence Engine is unavailable.")

    else:
        try:
            # 1. Resolve futures data for the selected index.
            futures_result = futures_data.get(index_name)

            if futures_result is None:
                aliases = {
                    "NIFTY 50": ["NIFTY", "NIFTY FUT"],
                    "BANK NIFTY": ["BANKNIFTY", "BANK NIFTY FUT"]
                }
                for key in aliases.get(index_name, []):
                    if key in futures_data:
                        futures_result = futures_data[key]
                        break

            # 2. Accept options only for the selected index and
            # only when their fetch timestamp is recent.
            option_result = None
            stored_option = st.session_state["option_data"].get(option_index)

            if stored_option and option_index == index_name:
                fetched_at = stored_option.get("fetched_at")

                if fetched_at:
                    option_time = pd.Timestamp(fetched_at)

                    if option_time.tzinfo is None:
                        option_time = option_time.tz_localize(IST)
                    else:
                        option_time = option_time.tz_convert(IST)

                    option_age = (
                        pd.Timestamp.now(tz=IST) - option_time
                    ).total_seconds() / 60

                    if 0 <= option_age <= 20:
                        option_result = stored_option
                        candidate_lot_size = stored_option.get("lot_size")

                        if (
                            isinstance(candidate_lot_size, int)
                            and not isinstance(candidate_lot_size, bool)
                            and candidate_lot_size > 0
                        ):
                            active_lot_size = candidate_lot_size
                        else:
                            st.warning(
                                "Verified option lot size unavailable. "
                                "Risk approval is blocked."
                            )
                    else:
                        st.warning(
                            "Options evidence excluded because it is stale "
                            "or has an invalid timestamp."
                        )
                else:
                    st.warning(
                        "Options evidence excluded: fetch timestamp unavailable."
                    )

            elif stored_option:
                st.warning(
                    "Options evidence excluded: it belongs to a different index."
                )

            # 3. Derive a provisional direction, then build a quote-backed
            # option setup. The provisional pass cannot approve a trade.
            provisional = combined_engine.build_combined_intelligence(
                market_index=index_name,
                technical_df=df,
                futures_result=futures_result,
                options_result=option_result,
                options_index=index_name if option_result else None,
                regime_result=regime_result,
                mtf_result=mtf_result,
                news_items=st.session_state.get("market_news_items", []),
                risk_result={"risk_ok": False, "message": "Provisional direction only."},
                data_quality_report=None,
                validation_report=None,
                strategy_validation=None,
                max_data_age_minutes=20
            )

            active_setup = {"available": False, "message": "Fresh option data and a clear market direction are required."}
            entry = stop = target = 0.0
            trade_side = "LONG"
            quantity = 0

            provisional_confirmation = provisional.get("market_confirmation", {})
            provisional_direction = provisional.get("direction", "NEUTRAL")
            provisional_is_confirmed = (
                provisional_confirmation.get("status") == "CONFIRMED"
                and provisional.get("freshness_ok") is True
                and not provisional.get("conflicts")
                and provisional.get("proposed_decision") in {"BUY SETUP", "BEARISH SETUP"}
                and provisional_direction in {"BULLISH", "BEARISH"}
            )

            if (
                option_result is not None
                and active_lot_size is not None
                and trade_setup_engine is not None
                and provisional_is_confirmed
            ):
                active_setup = trade_setup_engine.build_option_setup(
                    option_result.get("option_chain"),
                    provisional_direction,
                    active_lot_size,
                    risk_limit,
                    brokerage_per_order=20,
                    slippage_per_unit=0,
                    stop_fraction=0.25,
                    reward_multiple=3.5,
                    max_quantity=int(max_paper_quantity)
                )
            elif not provisional_is_confirmed:
                provisional_score = provisional.get("score")
                provisional_score_text = (
                    f"{float(provisional_score):.0f}"
                    if isinstance(provisional_score, (int, float))
                    else "unavailable"
                )
                provisional_decision = str(
                    provisional.get("proposed_decision", "WAIT")
                )
                provisional_reason = (
                    "Combined score is between -5 and +5; a bearish setup requires a score of -5 or lower, and a bullish setup requires +5 or higher."
                    if provisional_direction == "NEUTRAL"
                    else "The market confirmation, freshness, conflict or setup-direction gate has not passed."
                )
                active_setup = {
                    "available": False,
                    "message": (
                        f"No setup: final combined direction is {provisional_direction} "
                        f"(score {provisional_score_text}; decision {provisional_decision}). "
                        f"{provisional_reason} The timeframe/regime bias alone is not enough. "
                        "Wait for a qualifying combined signal; no contract or prices are proposed."
                    )
                }

            if active_setup.get("available") is True:
                entry = float(active_setup["entry"])
                stop = float(active_setup["stop_loss"])
                target = float(active_setup["target"])
                quantity = int(active_setup["quantity"])

            risk_result = {
                "risk_ok": bool(active_setup.get("available") is True),
                "message": active_setup.get("message", "No verified option setup is available."),
                "quantity": quantity,
                "estimated_loss": active_setup.get("risk", {}).get("estimated_loss"),
                "risk_limit": risk_limit,
            }

            # 4. Run the independent data-quality check.
            quality_report = None

            if quality_engine is not None:
                try:
                    quality_report = quality_engine.check_data_quality(
                        df,
                        max_age_minutes=20,
                        expected_interval_minutes=5,
                        instrument_type="index"
                    )
                    st.session_state["combined_quality_report"] = quality_report
                except Exception as quality_error:
                    st.warning(
                        f"Data-quality check failed: {quality_error}"
                    )

            # 5. Run the full audit once, then isolate this index.
            validation_report = None

            if audit_engine is not None:
                try:
                    full_audit = audit_engine.run_dashboard_audit(
                        st.session_state.get("market_data", {}),
                        st.session_state.get("futures_data", {}),
            selected_index=index_name
                    )

                    st.session_state["automated_audit_report"] = full_audit

                    all_reports = full_audit.get("reports", {})
                    selected_reports = {
                        name: report
                        for name, report in all_reports.items()
                        if name.lower().startswith(index_name.lower())
                    }

                    selected_statuses = [
                        str(report.get("status", "UNKNOWN")).upper()
                        for report in selected_reports.values()
                    ]

                    if "RED" in selected_statuses:
                        selected_status = "RED"
                    elif "AMBER" in selected_statuses:
                        selected_status = "AMBER"
                    elif selected_statuses and all(
                        status == "GREEN" for status in selected_statuses
                    ):
                        selected_status = "GREEN"
                    else:
                        selected_status = "UNKNOWN"

                    validation_report = {
                        "overall_status": selected_status,
                        "reports": selected_reports
                    }

                except Exception as audit_error:
                    st.warning(
                        f"Independent validation failed: {audit_error}"
                    )

            # 6. Gather news headlines as context only.
            news_items = st.session_state.get(
                "market_news_items", []
            )

            # 7. Call the central seven-engine coordinator.
            combined_result = combined_engine.build_combined_intelligence(
                market_index=index_name,
                technical_df=df,
                futures_result=futures_result,
                options_result=option_result,
                options_index=index_name if option_result else None,
                regime_result=regime_result,
                mtf_result=mtf_result,
                news_items=news_items,
                risk_result=risk_result,
                data_quality_report=quality_report,
                validation_report=validation_report,
                                strategy_validation=st.session_state.get("strategy_validation_report") if isinstance(st.session_state.get("strategy_validation_report"), dict) and st.session_state["strategy_validation_report"].get("market_index") == index_name and st.session_state["strategy_validation_report"].get("last_candle_time") == str(df["time"].iloc[-1]) else None,
                max_data_age_minutes=20
            )

            st.session_state["combined_intelligence_result"] = combined_result

            # Display the central decision and its safety gates.
            st.subheader(
                "Final paper decision: " + str(combined_result.get("decision", "WAIT"))
            )

            st.write(
                "**Market direction:**",
                combined_result.get("direction", "UNKNOWN")
            )

            st.markdown("#### Proposed paper-trade levels (option premium in ₹)")
            if active_setup.get("available") is True:
                level_col1, level_col2, level_col3 = st.columns(3)
                level_col1.metric("ENTRY (ASK)", f"₹{float(active_setup['entry']):,.2f}")
                level_col2.metric("STOP LOSS", f"₹{float(active_setup['stop_loss']):,.2f}")
                level_col3.metric("TARGET", f"₹{float(active_setup['target']):,.2f}")
                st.success(
                    f"Contract: {active_setup['strike']:,.0f} "
                    f"{active_setup['option_type']} | "
                    f"Quantity: {active_setup['quantity']} units"
                )
                st.caption(
                    active_setup.get("message", "")
                    + f" Spread: {active_setup['spread_percent']:.2f}%. "
                    + f"Cost-adjusted reward/risk: {active_setup['reward_risk']['reward_risk']}:1."
                )
            else:
                unavailable_col1, unavailable_col2, unavailable_col3 = st.columns(3)
                unavailable_col1.metric("ENTRY (ASK)", "Unavailable")
                unavailable_col2.metric("STOP LOSS", "Unavailable")
                unavailable_col3.metric("TARGET", "Unavailable")
                st.warning(
                    "No numerical levels are being invented. Setup blocker: "
                    + str(active_setup.get("message", "Verified setup unavailable."))
                )

                # Observation-only option candidate: this does not override
                # the combined score, risk gate or paper-trade eligibility.
                watch_confirmation = provisional.get("market_confirmation", {})
                watch_regime = str(watch_confirmation.get("regime_direction", "")).upper()
                watch_mtf = str(watch_confirmation.get("multi_timeframe_direction", "")).upper()
                watch_direction = (
                    watch_regime
                    if watch_regime in {"BULLISH", "BEARISH"} and watch_regime == watch_mtf
                    else None
                )
                watch_basis = "REGIME + MULTI-TIMEFRAME CONFIRMATION"
                # Link the one-minute early-warning engine to the option planner.
                # This remains observation-only and cannot override final gates.
                intraday_watch_result = {"status": "UNAVAILABLE", "direction": "NEUTRAL", "signal": "WAIT"}
                intraday_watch_df = st.session_state.get("intraday_data", {}).get(index_name)
                if intraday_signal_engine is not None and isinstance(intraday_watch_df, pd.DataFrame) and not intraday_watch_df.empty:
                    try:
                        intraday_watch_result = intraday_signal_engine.analyse_intraday(intraday_watch_df)
                    except Exception as intraday_watch_error:
                        st.caption(f"One-minute option watch unavailable: {intraday_watch_error}")
                if watch_direction is None and intraday_watch_result.get("direction") in {"BULLISH", "BEARISH"}:
                    watch_direction = intraday_watch_result["direction"]
                    watch_basis = "ONE-MINUTE EARLY WARNING — OBSERVATION ONLY"
                watch_chain = option_result.get("option_chain") if isinstance(option_result, dict) else None

                if watch_direction and isinstance(watch_chain, pd.DataFrame) and not watch_chain.empty:
                    watch_type = "CE" if watch_direction == "BULLISH" else "PE"
                    watch_key_col = f"{watch_type}_Instrument_Key"
                    watch_bid_col = f"{watch_type}_Bid"
                    watch_ask_col = f"{watch_type}_Ask"
                    watch_ltp_col = f"{watch_type}_LTP"
                    watch_required = {"strike", "spot", watch_key_col, watch_bid_col, watch_ask_col, watch_ltp_col}
                    if watch_required.issubset(watch_chain.columns):
                        watch_frame = watch_chain.copy()
                        for watch_col in ("strike", "spot", watch_bid_col, watch_ask_col, watch_ltp_col):
                            watch_frame[watch_col] = pd.to_numeric(watch_frame[watch_col], errors="coerce")
                        watch_frame = watch_frame.dropna(subset=["strike", "spot", watch_bid_col, watch_ask_col, watch_ltp_col])
                        watch_frame = watch_frame[
                            (watch_frame["strike"] > 0) & (watch_frame["spot"] > 0)
                            & (watch_frame[watch_bid_col] > 0)
                            & (watch_frame[watch_ask_col] >= watch_frame[watch_bid_col])
                            & (watch_frame[watch_ltp_col] > 0)
                            & watch_frame[watch_key_col].notna()
                        ].copy()
                        if not watch_frame.empty:
                            watch_frame["watch_spread"] = (
                                watch_frame[watch_ask_col] - watch_frame[watch_bid_col]
                            ) / ((watch_frame[watch_ask_col] + watch_frame[watch_bid_col]) / 2)
                            watch_frame = watch_frame[watch_frame["watch_spread"] <= 0.10]
                        if not watch_frame.empty:
                            watch_frame["atm_distance"] = (watch_frame["strike"] - watch_frame["spot"]).abs()
                            watch_row = watch_frame.sort_values(["atm_distance", "watch_spread"]).iloc[0]
                            watch_entry = float(watch_row[watch_ask_col])
                            watch_stop = round(watch_entry * 0.75, 2)
                            watch_target = round(watch_entry + (watch_entry - watch_stop) * 3.5, 2)
                            st.markdown("#### Option-chain watch candidate — NOT an approved trade")
                            st.info(
                                f"{watch_direction} bias from {watch_basis}. "
                                f"Observe BUY {watch_type} at strike {float(watch_row['strike']):,.0f} "
                                f"({str(watch_row.get('expiry', 'expiry unavailable'))}). "
                                "The combined evidence score has not passed the trade threshold. This watch item is not an approved entry."
                            )
                            watch_cols = st.columns(3)
                            watch_cols[0].metric("Option LTP", f"₹{float(watch_row[watch_ltp_col]):,.2f}")
                            watch_cols[1].metric("Bid / Ask", f"₹{float(watch_row[watch_bid_col]):,.2f} / ₹{float(watch_row[watch_ask_col]):,.2f}")
                            watch_cols[2].metric("Spread", f"{float(watch_row['watch_spread']) * 100:.2f}%")
                            st.caption(
                                f"Observation-only reference entry (ask) ₹{watch_entry:,.2f}; "
                                f"illustrative stop ₹{watch_stop:,.2f}; illustrative target ₹{watch_target:,.2f}. "
                                "The 25% stop and 3.5R target are experimental assumptions, not validated rules. "
                                "This watch candidate cannot be submitted as a paper trade."
                            )
                        else:
                            st.caption(f"No clean {watch_type} watch contract: valid two-sided quotes with spread at or below 10% were not found.")
                    else:
                        st.caption("Option-chain watch candidate unavailable: required strike, LTP, bid/ask or instrument-key fields are missing.")
                elif not watch_direction:
                    st.caption("No directional option watch candidate: regime and multi-timeframe direction do not agree.")
                else:
                    st.caption("Option-chain watch candidate unavailable: fetch a fresh option chain for this index.")

            st.write(
                "**Evidence score:**",
                combined_result.get("score", 0)
            )
            
            # Explain exactly where the combined evidence score comes from.
            score_parts = combined_result.get("score_components", {})

            st.markdown("#### Evidence score breakdown")

            score_col1, score_col2, score_col3 = st.columns(3)

            with score_col1:
                st.metric(
                    "Technical score",
                    score_parts.get("technical", 0)
                )

            with score_col2:
                st.metric(
                    "Futures score",
                    score_parts.get("futures", 0)
                )

            with score_col3:
                st.metric(
                    "Options score",
                    score_parts.get("options", 0)
                )

            market_confirmation = combined_result.get(
                "market_confirmation", {}
            )

            st.markdown("#### Market confirmation")

            st.write(
                "**Market regime:**",
                market_confirmation.get("regime_direction", "Unavailable")
            )

            st.write(
                "**Multi-timeframe direction:**",
                market_confirmation.get(
                    "multi_timeframe_direction", "Unavailable"
                )
            )

            st.write(
                "**Confirmation status:**",
                market_confirmation.get("status", "Unknown")
            )

            risk_status = combined_result.get(
                "engines", {}
            ).get("5_risk_intelligence", {})

            st.markdown("#### Independent risk approval")

            st.write(
                "**Risk status:**",
                risk_status.get("status", "UNKNOWN")
            )

            st.write(
                "**Risk explanation:**",
                risk_status.get("detail", "No risk explanation supplied.")
            )

            st.write(
                "**Confidence:**",
                combined_result.get("confidence", "LOW")
            )

            st.write(
                "**Validated strategy status:**",
                "PASSED" if combined_result.get("strategy_validated") else "NOT VALIDATED"
            )
            st.write(
                "**Experimental paper-practice eligible:**",
                combined_result.get("practice_only_eligible", False)
            )
            if combined_result.get("practice_only_eligible") and not combined_result.get("strategy_validated"):
                st.warning(
                    "EXPERIMENTAL PRACTICE ONLY: You may record simulated trades after all market, quote, data-quality and risk gates pass. The strategy has not passed historical validation. This does not enable live orders."
                )
            st.caption(combined_result.get("explanation", ""))

            st.markdown("#### Seven engine status")

            for engine_name, engine_status in combined_result.get(
                "engines", {}
            ).items():
                st.write(
                    f"**{engine_name.replace('_', ' ').title()}:** "
                    f"{engine_status.get('status', 'UNKNOWN')} — "
                    f"{engine_status.get('detail', '')}"
                )

            if combined_result.get("conflicts"):
                st.warning("Engine conflicts detected:")
                for item in combined_result["conflicts"]:
                    st.write("- " + str(item))

            if combined_result.get("reasons"):
                with st.expander("Supporting evidence"):
                    for item in combined_result["reasons"]:
                        st.write("- " + str(item))

            if combined_result.get("warnings"):
                with st.expander("Warnings and limitations"):
                    for item in combined_result["warnings"]:
                        st.write("- " + str(item))

            st.info(combined_result.get("safety_notice", ""))

        except Exception as ex:
            st.error(
                f"Combined Intelligence calculation needs correction: {ex}"
            )

else:
    st.info("Fetch market data first.")



# =========================================================
# 13. RISK MANAGEMENT
# =========================================================

st.header("9. Risk Management")


if entry > 0 and stop > 0 and active_lot_size is not None:

    valid_stop = (
        stop < entry if trade_side == "LONG"
        else stop > entry
    )

    if not valid_stop:
        st.error(
            f"Invalid stop loss for a {trade_side} trade. "
            "LONG requires stop below entry; SHORT requires stop above entry."
        )
    else:
        estimated_loss = abs(entry - stop) * quantity

        col1, col2 = st.columns(2)

        with col1:
            st.metric(
                "Estimated Loss Before Charges",
                f"₹{estimated_loss:,.2f}"
            )

        with col2:
            st.metric(
                "Risk Budget",
                f"₹{risk_limit:,.2f}"
            )

        if estimated_loss > risk_limit:
            st.error(
                "Risk limit exceeded. Reduce quantity or reconsider the trade."
            )
        else:
            st.success(
                "Estimated loss is within the configured risk limit."
            )

        valid_target = (
            target > entry if trade_side == "LONG"
            else target < entry
        )

        if target > 0 and valid_target:
            reward = abs(target - entry) * quantity

            reward_risk = (
                reward / estimated_loss
                if estimated_loss > 0
                else None
            )

            if reward_risk is not None:
                st.metric(
                    "Indicative Reward / Risk",
                    f"{reward_risk:.2f}:1"
                )
        elif target > 0:
            st.warning(
                f"Invalid target for a {trade_side} trade."
            )

        if risk_engine is not None and active_lot_size is not None and risk_limit > 0:
            try:
                sizing = risk_engine.calculate_position_size(
                    entry_price=entry,
                    stop_loss=stop,
                    max_risk=risk_limit,
                    lot_size=active_lot_size,
                    side=trade_side,
                    max_quantity=int(quantity)
                )

                st.write(
                    f"Risk-engine quantity estimate: "
                    f"{sizing.get('quantity', 0)} "
                    f"| Estimated risk: "
                    f"₹{sizing.get('estimated_loss', 0):,.2f}"
                )
                st.caption(sizing.get("message", ""))

            except Exception as ex:
                st.caption(
                    f"Advanced risk calculation unavailable: {ex}"
                )
        else:
            st.warning(
                "Advanced risk sizing blocked: fresh option data, "
                "verified contract lot size and positive risk budget are required."
            )
else:
    st.info("Risk levels are generated only after a fresh option chain and a clear combined market direction are available.")


# =========================================================
# 14. PAPER TRADING
# =========================================================

st.header("10. Paper Trading")


if paper_engine is not None and journal_engine is not None:
    try:
        journal_engine.initialize_database()
        initial_capital = journal_engine.get_initial_capital(100000.0)
        existing_account_trades = journal_engine.get_all_trades()
        if not existing_account_trades:
            st.caption("Virtual account setup — this balance is simulated only and never touches your bank or Upstox funds.")
            capital_input = st.number_input(
                "Starting Virtual Capital (₹)",
                min_value=1000.0,
                value=float(initial_capital),
                step=5000.0,
                key="paper_initial_capital_input"
            )
            if st.button("Save Virtual Starting Capital"):
                initial_capital = journal_engine.set_initial_capital(capital_input)
                st.success(f"Virtual starting capital set to ₹{initial_capital:,.2f}.")
                st.rerun()
        else:
            st.metric("Virtual Starting Capital", f"₹{initial_capital:,.2f}")
            st.caption("Starting capital is locked after the first paper trade to preserve the integrity of the performance record.")

        paper_mode = st.radio(
            "Practice mode",
            ["Manual learning trade", "Intelligence-approved setup"],
            horizontal=True,
            key="paper_practice_mode",
            help=(
                "Manual learning lets you practise a verified option contract with virtual money "
                "even when the signal engine says WAIT. It does not bypass fresh quote, lot-size, "
                "capital, stop-loss or risk checks."
            ),
        )
        manual_practice = paper_mode == "Manual learning trade"
        if manual_practice:
            st.info(
                "Manual learning mode: choose a verified CE or PE contract, simulate buying at the live ask, "
                "set your own stop and target, then monitor P&L and sell/close the virtual position. "
                "This is separate from intelligence-approved strategy results."
            )

        stored_option_for_form = st.session_state.get(
            "option_data", {}
        ).get(index_name)

        contract_options = {}
        contract_estimated_costs = {}

        if isinstance(stored_option_for_form, dict):
            option_chain = stored_option_for_form.get("option_chain")

            if isinstance(option_chain, pd.DataFrame):
                for _, option_row in option_chain.iterrows():
                    strike = option_row.get("strike")
                    expiry = option_row.get("expiry")

                    for option_type, key_column, ltp_column in [
                        ("CE", "CE_Instrument_Key", "CE_LTP"),
                        ("PE", "PE_Instrument_Key", "PE_LTP"),
                    ]:
                        contract_key = option_row.get(key_column)
                        indicative_ltp = safe_number(option_row.get(ltp_column))

                        if (
                            pd.notna(contract_key)
                            and str(contract_key).strip()
                        ):
                            estimated_cost = (
                                indicative_ltp * int(stored_option_for_form.get("lot_size") or 0)
                                if indicative_ltp is not None
                                and indicative_ltp > 0
                                and int(stored_option_for_form.get("lot_size") or 0) > 0
                                else None
                            )
                            cost_label = (
                                f" | est. 1 lot ₹{estimated_cost:,.0f}"
                                if estimated_cost is not None
                                else " | premium estimate unavailable"
                            )
                            label = f"{strike} {option_type} | {expiry}{cost_label}"
                            contract_options[label] = str(contract_key).strip()
                            contract_estimated_costs[label] = estimated_cost

        paper_lot_size = None

        if isinstance(stored_option_for_form, dict):
            candidate_lot = stored_option_for_form.get("lot_size")

            if (
                isinstance(candidate_lot, int)
                and not isinstance(candidate_lot, bool)
                and candidate_lot > 0
            ):
                paper_lot_size = candidate_lot

        if paper_lot_size is not None:
            st.info(
                f"Verified option lot size: {paper_lot_size} "
                f"units. Paper quantity must be a multiple "
                f"of {paper_lot_size}."
            )
        else:
            st.warning(
                "Verified option lot size unavailable. "
                "Paper trading will remain blocked."
            )

        # Estimate remaining virtual cash for contract discovery. This is
        # informational only; submission repeats all capital checks using the live ask.
        account_trades_for_picker = journal_engine.get_all_trades()
        picker_realised_pnl = sum(
            float(t.get("net_pnl") or 0)
            for t in account_trades_for_picker
            if str(t.get("status", "")).upper() == "CLOSED"
        )
        picker_committed_capital = sum(
            float(t.get("entry_price") or 0) * int(t.get("quantity") or 0)
            for t in account_trades_for_picker
            if str(t.get("status", "")).upper() == "OPEN"
        )
        picker_available_cash = max(
            0.0, float(initial_capital) + picker_realised_pnl - picker_committed_capital
        )

        # Put contracts estimated to fit the available cash first, with the
        # lowest indicative one-lot premium first. Estimates use option-chain
        # LTP only; final execution still requires a fresh ask and capital check.
        contract_labels = list(contract_options.keys())
        contract_labels.sort(
            key=lambda label: (
                contract_estimated_costs.get(label) is None
                or contract_estimated_costs.get(label) > picker_available_cash,
                contract_estimated_costs.get(label)
                if contract_estimated_costs.get(label) is not None
                else float("inf"),
                label,
            )
        )
        affordable_estimates = [
            (label, contract_estimated_costs[label])
            for label in contract_labels
            if contract_estimated_costs.get(label) is not None
            and contract_estimated_costs[label] <= picker_available_cash
        ]

        # Buying a CE or PE is a LONG option position. Market bias is
        # represented by contract type, not by shorting the option premium.
        paper_side = "LONG"
        if isinstance(stored_option_for_form, dict):
            st.caption("Option position side: LONG (CE for bullish bias / PE for bearish bias).")

        with st.form("paper_trade_form"):
            st.caption(
                "Simulation only — this form never sends "
                "an order to Upstox."
            )

            if contract_options:
                proposed_key = active_setup.get("instrument_key")
                proposed_index = next(
                    (i for i, label in enumerate(contract_labels)
                     if contract_options[label] == proposed_key
                     and (
                         contract_estimated_costs.get(label) is None
                         or contract_estimated_costs.get(label) <= picker_available_cash
                     )),
                    0
                )
                paper_contract_label = st.selectbox(
                    "Verified Option Contract (affordable estimates shown first)",
                    contract_labels,
                    index=proposed_index,
                    help=(
                        "Estimated one-lot cost uses option-chain LTP × verified lot size. "
                        "Choose a contract estimated to fit your virtual cash. The final check "
                        "uses a fresh live ask, so an estimate cannot guarantee execution."
                    )
                )
                paper_symbol = contract_options[paper_contract_label]
                selected_estimated_cost = contract_estimated_costs.get(
                    paper_contract_label
                )
                if selected_estimated_cost is not None:
                    st.metric(
                        "Estimated cost for one lot",
                        f"₹{selected_estimated_cost:,.2f}",
                        delta=(
                            f"Approx. ₹{picker_available_cash - selected_estimated_cost:,.2f} remaining"
                            if selected_estimated_cost <= picker_available_cash
                            else f"Approx. ₹{selected_estimated_cost - picker_available_cash:,.2f} over budget"
                        ),
                        delta_color="normal" if selected_estimated_cost <= picker_available_cash else "inverse",
                    )
                else:
                    st.warning(
                        "Option-chain LTP is unavailable for this contract. "
                        "The live-ask capital check will decide whether it can be paper traded."
                    )
                if affordable_estimates:
                    st.caption(
                        f"{len(affordable_estimates)} contract(s) have an indicative one-lot cost "
                        f"within your ₹{picker_available_cash:,.0f} available virtual cash. "
                        "They are listed first."
                    )
                else:
                    st.warning(
                        "No contract currently has an indicative one-lot LTP cost within your "
                        f"₹{picker_available_cash:,.0f} virtual cash. Refresh the option chain or "
                        "use a larger practice balance only if that reflects your intended learning budget."
                    )
            else:
                st.warning(
                    "Fetch a fresh option chain with verified "
                    "contract keys before paper trading."
                )
                paper_symbol = ""

            p1, p2, p3 = st.columns(3)

            with p1:
                paper_entry = st.number_input(
                    "Indicative Entry Price (actual simulated buy fills at live ask)",
                    min_value=0.01,
                    value=max(0.01, float(active_setup.get("entry", 1.0) or 1.0)),
                    step=0.05,
                    disabled=not manual_practice,
                    help="The final entry is the verified live best ask fetched when you submit the virtual buy."
                )

            
            with p2:
                paper_qty_step = (
                    paper_lot_size
                    if paper_lot_size is not None
                    else 1
                )

                paper_qty_default = (
                int(active_setup.get("quantity", paper_qty_step))
                if active_setup.get("available") is True
                else paper_qty_step
            )

                paper_qty = st.number_input(
                    "Paper Quantity",
                    min_value=1,
                    value=paper_qty_default,
                    step=paper_qty_step,
                    help=(
                        "Enter quantity in multiples of the "
                        "verified option lot size."
                    )
                )


            with p3:
                default_entry = max(0.05, float(active_setup.get("entry", 1.0) or 1.0))
                if active_setup.get("available") is True:
                    default_stop_pct = max(
                        1.0,
                        min(80.0, (default_entry - float(active_setup.get("stop_loss", default_entry * 0.75))) / default_entry * 100)
                    )
                    default_target_pct = max(
                        1.0,
                        min(300.0, (float(active_setup.get("target", default_entry * 1.5)) - default_entry) / default_entry * 100)
                    )
                else:
                    default_stop_pct = 25.0
                    default_target_pct = 50.0
                paper_stop_pct = st.number_input(
                    "Stop Loss distance (%)",
                    min_value=1.0,
                    max_value=80.0,
                    value=round(default_stop_pct, 1),
                    step=1.0,
                    disabled=not manual_practice,
                    help="For a virtual option BUY, stop is calculated below the actual live ask fill."
                )

                paper_target_pct = st.number_input(
                    "Target distance (%)",
                    min_value=1.0,
                    max_value=300.0,
                    value=round(default_target_pct, 1),
                    step=1.0,
                    disabled=not manual_practice,
                    help="For a virtual option BUY, target is calculated above the actual live ask fill."
                )

                paper_notes = st.text_input(
                    "Trade notes (optional)"
                )

            create_paper = st.form_submit_button(
                "BUY with Virtual Capital" if manual_practice
                else "Create Intelligence-approved Paper Trade"
            )


        if create_paper:
            stored_option = st.session_state.get(
                "option_data", {}
            ).get(index_name)

            combined_state = st.session_state.get(
                "combined_intelligence_result", {}
            )

            gate_errors = []

            # Revalidate the selected contract using a fresh exchange quote at order submission.
            # Buy simulation assumes the best ask; long-option liquidation marks use the best bid.
            # Initialize all dependent values before quote retrieval so a failed quote
            # cannot cause an UnboundLocalError later in the safety checks.
            entry_quote = None
            entry_provider_time = None
            paper_stop = None
            paper_target = None
            if paper_symbol:
                try:
                    entry_quote = market_data.fetch_full_market_quote(token, paper_symbol)
                    if entry_quote.get("instrument_key") != paper_symbol:
                        raise RuntimeError("Quote instrument does not match the selected option contract.")
                    provider_stamp = entry_quote.get("timestamp")
                    if provider_stamp is None:
                        raise RuntimeError("Exchange timestamp missing; simulated entry blocked.")
                    if isinstance(provider_stamp, (int, float)):
                        stamp_unit = "ms" if float(provider_stamp) > 1e11 else "s"
                        entry_provider_time = pd.to_datetime(provider_stamp, unit=stamp_unit, utc=True)
                    else:
                        entry_provider_time = pd.to_datetime(provider_stamp, utc=True, errors="coerce")
                    if pd.isna(entry_provider_time):
                        raise RuntimeError("Exchange timestamp is invalid; simulated entry blocked.")
                    entry_provider_time = entry_provider_time.tz_convert(IST)
                    entry_age = (pd.Timestamp.now(tz=IST) - entry_provider_time).total_seconds()
                    if entry_age < -10 or entry_age > 90:
                        raise RuntimeError(f"Exchange quote is stale ({entry_age:.0f}s old); simulated entry blocked.")
                    live_bid = safe_number(entry_quote.get("bid_price"))
                    live_ask = safe_number(entry_quote.get("ask_price"))
                    if live_bid is None or live_ask is None or live_bid <= 0 or live_ask < live_bid:
                        raise RuntimeError("A valid two-sided best bid/ask is required for simulated entry.")
                    spread_fraction = (live_ask - live_bid) / ((live_ask + live_bid) / 2)
                    if spread_fraction > 0.10:
                        raise RuntimeError("Live bid/ask spread exceeds the 10% execution-quality limit.")
                    # Simulated buy fills at ask. Keep manual practice levels user-defined;
                    # intelligence-approved mode retains the engine's configured risk template.
                    paper_entry = float(live_ask)
                    if manual_practice:
                        paper_stop = round(paper_entry * (1 - float(paper_stop_pct) / 100), 2)
                        paper_target = round(paper_entry * (1 + float(paper_target_pct) / 100), 2)
                    else:
                        paper_stop = round(paper_entry * 0.75, 2)
                        paper_target = round(paper_entry + (paper_entry - paper_stop) * 3.5, 2)
                except Exception as quote_error:
                    gate_errors.append(f"Fresh executable quote check failed: {quote_error}")
            else:
                gate_errors.append("No verified option contract is selected.")

            # Capital guard: do not allow the simulated position to exceed
            # uncommitted virtual cash after realised P&L and open positions.
            account_trades = journal_engine.get_all_trades()
            realised_pnl = sum(
                float(t.get("net_pnl") or 0)
                for t in account_trades
                if str(t.get("status", "")).upper() == "CLOSED"
            )
            committed_capital = sum(
                float(t.get("entry_price") or 0) * int(t.get("quantity") or 0)
                for t in account_trades
                if str(t.get("status", "")).upper() == "OPEN"
            )
            available_virtual_cash = initial_capital + realised_pnl - committed_capital
            proposed_investment = float(paper_entry) * int(paper_qty)
            if proposed_investment > available_virtual_cash:
                gate_errors.append(
                    f"Insufficient virtual cash. Required ₹{proposed_investment:,.2f}; "
                    f"available ₹{max(0.0, available_virtual_cash):,.2f}."
                )

            if not isinstance(stored_option, dict):
                gate_errors.append("Fresh option-chain evidence is missing.")
                
            if isinstance(stored_option, dict):
                verified_chain = stored_option.get("option_chain")

                if not isinstance(verified_chain, pd.DataFrame):
                    gate_errors.append(
                        "Verified option-chain records are unavailable."
                    )
                else:
                    verified_keys = set()

                    for key_column in [
                        "CE_Instrument_Key",
                        "PE_Instrument_Key",
                    ]:
                        if key_column in verified_chain.columns:
                            verified_keys.update(
                                verified_chain[key_column]
                                .dropna()
                                .astype(str)
                                .str.strip()
                            )

                    if not paper_symbol or paper_symbol not in verified_keys:
                        gate_errors.append(
                            "Selected contract is not present in the verified option chain."
                        )


            if not manual_practice:
                if not isinstance(combined_state, dict):
                    gate_errors.append("Combined intelligence result is missing.")
                else:
                    if combined_state.get("practice_only_eligible") is not True:
                        gate_errors.append(
                            "Intelligence-approved practice is blocked because one or more market, freshness, data-quality, independent-validation, direction or risk gates have not passed."
                        )
                    if combined_state.get("risk_ok") is not True:
                        gate_errors.append("Combined risk approval has failed.")
                    if active_setup.get("available") is not True:
                        gate_errors.append("A current verified option setup is unavailable.")
                    elif paper_symbol != active_setup.get("instrument_key"):
                        gate_errors.append("Selected contract differs from the engine's verified proposed contract.")
                    if combined_state.get("direction") != active_setup.get("market_direction"):
                        gate_errors.append("Market direction changed; refresh the setup before paper entry.")

            if paper_side != "LONG":
                gate_errors.append("Option buying is modelled as a LONG option position; choose CE or PE and sell/close it later.")

            lot_size = None

            if isinstance(stored_option, dict):
                try:
                    option_time = pd.Timestamp(
                        stored_option.get("fetched_at")
                    )

                    if option_time.tzinfo is None:
                        option_time = option_time.tz_localize(IST)
                    else:
                        option_time = option_time.tz_convert(IST)

                    age_minutes = (
                        pd.Timestamp.now(tz=IST) - option_time
                    ).total_seconds() / 60

                    if not 0 <= age_minutes <= 20:
                        gate_errors.append(
                            "Option-chain evidence is stale."
                        )

                    if stored_option.get("expiry") != st.session_state.get(
                        f"expiry_{index_name}"
                    ):
                        gate_errors.append(
                            "Option expiry does not match the selected expiry."
                        )

                    candidate_lot = stored_option.get("lot_size")

                    if (
                        isinstance(candidate_lot, int)
                        and not isinstance(candidate_lot, bool)
                        and candidate_lot > 0
                    ):
                        lot_size = candidate_lot
                    else:
                        gate_errors.append(
                            "Verified option lot size is unavailable."
                        )

                except Exception:
                    gate_errors.append(
                        "Option-chain freshness could not be verified."
                    )

            if lot_size is not None:
                if int(paper_qty) % lot_size != 0:
                    gate_errors.append(
                        f"Quantity must be a multiple of {lot_size}."
                    )

            valid_levels = (
                paper_stop is not None
                and paper_target is not None
                and paper_entry is not None
                and (
                    paper_stop < paper_entry < paper_target
                    if paper_side == "LONG"
                    else paper_target < paper_entry < paper_stop
                )
            )

            if not valid_levels and not any(
                str(error).startswith("Fresh executable quote check failed:")
                for error in gate_errors
            ):
                gate_errors.append(
                    "Entry, stop-loss and target are invalid for this direction."
                )
            elif not valid_levels:
                gate_errors.append(
                    "Stop-loss and target could not be calculated because the live quote failed."
                )

            paper_risk = None

            if not gate_errors:
                try:
                    # Manual learning mode deliberately does not require an
                    # intelligence-generated setup. It still requires all
                    # independent execution, contract, capital and risk gates
                    # validated above. Intelligence-approved mode must have
                    # a current quote-backed setup.
                    if (
                        not manual_practice
                        and active_setup.get("available") is not True
                    ):
                        gate_errors.append(
                            "No current quote-backed option setup is available."
                        )
                    paper_risk = risk_engine.calculate_position_size(
                        entry_price=paper_entry,
                        stop_loss=paper_stop,
                        max_risk=risk_limit,
                        lot_size=lot_size,
                        side=paper_side,
                        max_quantity=int(paper_qty)
                    )

                    if (
                        paper_risk.get("risk_ok") is not True
                        or paper_risk.get("quantity") != int(paper_qty)
                    ):
                        gate_errors.append(
                            "Requested paper quantity exceeds approved risk sizing."
                        )

                    if not gate_errors:
                        reward_risk_check = risk_engine.calculate_trade_risk(
                            entry_price=paper_entry,
                            stop_loss=paper_stop,
                            target_price=paper_target,
                            quantity=int(paper_qty),
                            side=paper_side,
                            brokerage_per_order=20,
                            slippage_per_unit=0,
                            number_of_orders=2,
                        )
                        net_reward_risk = reward_risk_check.get("reward_risk")
                        minimum_rr = 1.0 if manual_practice else 3.0
                        if net_reward_risk is None or net_reward_risk < minimum_rr:
                            gate_errors.append(
                                f"Cost-adjusted reward/risk must be at least 1:{minimum_rr:.0f}. "
                                f"Current ratio: {net_reward_risk if net_reward_risk is not None else 'unavailable'}."
                            )

                except Exception as ex:
                    gate_errors.append(
                        f"Paper risk calculation failed: {ex}"
                    )

            if gate_errors:
                st.error("PAPER TRADE BLOCKED — safety checks did not pass.")
                for error in gate_errors:
                    st.write("- " + error)

            else:
                # Persist the actual quote assumptions with the trade for later audit.
                quote_audit_note = (
                    f"ENTRY_EXECUTION=SIMULATED_AT_ASK; "
                    f"bid={entry_quote.get('bid_price')}; "
                    f"ask={entry_quote.get('ask_price')}; "
                    f"spread_pct={((float(entry_quote.get('ask_price')) - float(entry_quote.get('bid_price'))) / ((float(entry_quote.get('ask_price')) + float(entry_quote.get('bid_price'))) / 2) * 100):.2f}; "
                    f"exchange_time={entry_provider_time.isoformat()}; "
                    f"source={entry_quote.get('source')}"
                )
                setup_tag = "SETUP_SOURCE=MANUAL_PRACTICE" if manual_practice else "SETUP_SOURCE=INTELLIGENCE_APPROVED"
                paper_notes = " | ".join(
                    part for part in [setup_tag, str(paper_notes).strip(), quote_audit_note] if part
                )
                trade = paper_engine.create_paper_trade(
                    symbol=paper_symbol,
                    instrument_type="OPTION",
                    side=paper_side,
                    entry_price=paper_entry,
                    quantity=int(paper_qty),
                    stop_loss=paper_stop,
                    target_price=paper_target,
                    notes=paper_notes
                )

                journal_engine.save_trade(trade)
                st.success(
                    f"Virtual BUY recorded: {trade['trade_id']} | "
                    f"{trade['symbol']} | quantity {trade['quantity']} | "
                    f"simulated entry ₹{trade['entry_price']:.2f}. "
                    "No real order was sent."
                )
                st.rerun()
        saved_trades = journal_engine.get_all_trades()
        if saved_trades:
            closed_account_trades = [
                t for t in saved_trades
                if str(t.get("status", "")).upper() == "CLOSED"
            ]
            open_account_trades = [
                t for t in saved_trades
                if str(t.get("status", "")).upper() == "OPEN"
            ]
            realised_account_pnl = sum(float(t.get("net_pnl") or 0) for t in closed_account_trades)
            winning_account_trades = sum(1 for t in closed_account_trades if float(t.get("net_pnl") or 0) > 0)
            paper_strike_rate = (
                winning_account_trades / len(closed_account_trades) * 100
                if closed_account_trades else 0.0
            )
            deployed_account_capital = sum(
                float(t.get("entry_price") or 0) * int(t.get("quantity") or 0)
                for t in open_account_trades
            )
            unrealised_account_pnl = 0.0
            live_position_value = 0.0
            unmarked_positions = 0
            mark_lookup = st.session_state.get("paper_trade_marks", {})
            for open_trade in open_account_trades:
                mark_record = mark_lookup.get(open_trade.get("trade_id"), {})
                mark_record_data = mark_record.get("mark", {}) if isinstance(mark_record, dict) else {}
                if not isinstance(mark_record, dict) or not mark_record.get("ltp"):
                    unmarked_positions += 1
                    continue
                unrealised_account_pnl += float(mark_record_data.get("unrealized_net_pnl") or 0)
                live_position_value += float(mark_record.get("ltp") or 0) * int(open_trade.get("quantity") or 0)
            available_account_cash = initial_capital + realised_account_pnl - deployed_account_capital
            total_account_pnl = realised_account_pnl + unrealised_account_pnl
            account_equity = available_account_cash + live_position_value
            st.subheader("Virtual Account — Live Performance")
            acc1, acc2, acc3, acc4 = st.columns(4)
            acc1.metric("Available Virtual Cash", f"₹{available_account_cash:,.2f}")
            acc2.metric("Open Investment", f"₹{deployed_account_capital:,.2f}")
            acc3.metric(
                "Realised + Unrealised P&L",
                f"₹{total_account_pnl:,.2f}" if unmarked_positions == 0 else "Partially unavailable"
            )
            acc4.metric(
                "Estimated Account Equity",
                f"₹{account_equity:,.2f}" if unmarked_positions == 0 else "Awaiting live quotes"
            )
            st.caption(
                f"Closed trades: {len(closed_account_trades)} | Winning: {winning_account_trades} | "
                f"Strike rate: {paper_strike_rate:.1f}% | "
                f"Starting capital ₹{initial_capital:,.2f} | "
                f"Realised P&L ₹{realised_account_pnl:,.2f} | "
                + (
                    f"Open-position P&L ₹{unrealised_account_pnl:,.2f}."
                    if unmarked_positions == 0 else
                    f"{unmarked_positions} open position(s) have no current quote; total P&L/equity is withheld rather than guessed."
                )
            )
            if open_account_trades:
                open_rows = []
                for open_trade in open_account_trades:
                    mark_record = mark_lookup.get(open_trade.get("trade_id"), {})
                    mark_data = mark_record.get("mark", {}) if isinstance(mark_record, dict) else {}
                    open_rows.append({
                        "Trade": open_trade.get("trade_id"),
                        "Contract": open_trade.get("symbol"),
                        "Entry": open_trade.get("entry_price"),
                        "LTP": mark_record.get("ltp") if isinstance(mark_record, dict) else None,
                        "Stop Loss": open_trade.get("stop_loss"),
                        "Target": open_trade.get("target_price"),
                        "Quantity": open_trade.get("quantity"),
                        "Unrealised P&L": mark_data.get("unrealized_net_pnl"),
                        "Quote Time": mark_record.get("fetched_at") if isinstance(mark_record, dict) else None,
                    })
                st.subheader("Open Paper Positions")
                st.dataframe(pd.DataFrame(open_rows), use_container_width=True, hide_index=True)
                st.caption("Long-option P&L and simulated exits use the latest verified best bid as an estimated liquidation price. Polling can miss fast gaps; this is a simulation, not a guaranteed protective order.")
            if st.session_state.get("paper_auto_exits"):
                st.subheader("Automatic Simulated Exits")
                st.dataframe(pd.DataFrame(st.session_state["paper_auto_exits"][-10:]), use_container_width=True, hide_index=True)
            st.subheader("Paper Trade History")
            st.dataframe(pd.DataFrame(saved_trades), use_container_width=True, hide_index=True)

            manual_trades = [
                trade for trade in saved_trades
                if "SETUP_SOURCE=MANUAL_PRACTICE" in str(trade.get("notes", ""))
            ]
            intelligence_trades = [
                trade for trade in saved_trades
                if "SETUP_SOURCE=INTELLIGENCE_APPROVED" in str(trade.get("notes", ""))
            ]
            legacy_trades = [
                trade for trade in saved_trades
                if "SETUP_SOURCE=" not in str(trade.get("notes", ""))
            ]
            manual_performance = paper_engine.calculate_performance_metrics(manual_trades)
            performance = paper_engine.calculate_performance_metrics(intelligence_trades)
            st.subheader("Manual Learning Practice Results")
            mp1, mp2, mp3 = st.columns(3)
            mp1.metric("Manual trades closed", manual_performance["closed_trades"])
            mp2.metric("Manual win rate", f"{manual_performance['win_rate']:.1f}%")
            mp3.metric("Manual net P&L", f"₹{manual_performance['net_profit']:,.2f}")
            st.caption(
                "Manual practice results are kept separate from intelligence-approved strategy results. "
                "Older trades without a source tag are shown in the journal but excluded from these two strategy samples."
            )
            st.subheader("Intelligence-approved Strategy Performance")
            st.metric("Closed-trade sample", f"{performance['closed_trades']} / {performance['stronger_sample']}")
            st.caption(
                f"{performance['sample_status']}. A 30-trade sample is an initial checkpoint; "
                "100 closed trades is a larger review sample, not proof of profitability. "
                "Keep the same documented setup rules and include all outcomes."
            )
            perf1, perf2, perf3, perf4 = st.columns(4)
            perf1.metric("Win Rate", f"{performance['win_rate']:.1f}%")
            perf2.metric("Expectancy / Trade", f"₹{performance['expectancy_per_trade']:,.2f}")
            pf_value = performance["profit_factor"]
            perf3.metric("Profit Factor", f"{pf_value:.2f}" if pf_value is not None else "No losses yet")
            perf4.metric("Max Closed-Trade Drawdown", f"₹{performance['max_closed_trade_drawdown']:,.2f}")
            st.caption(
                f"Net recorded P&L: ₹{performance['net_profit']:,.2f} | "
                f"Average R: {performance['average_r_multiple'] if performance['average_r_multiple'] is not None else 'unavailable'} | "
                f"Gross profit: ₹{performance['gross_profit']:,.2f} | "
                f"Gross loss: ₹{performance['gross_loss']:,.2f}. "
                "These are historical simulated outcomes; fees, slippage, gaps and quote polling can materially change results."
            )
            open_trades = [t for t in saved_trades if str(t.get("status", "")).upper() == "OPEN"]
            if open_trades:
                trade_ids = [t["trade_id"] for t in open_trades]
                selected_trade_id = st.selectbox("Select virtual position to sell / close", trade_ids)
                st.caption("Virtual SELL uses the selected option's fresh best bid, reflecting the estimated price received when closing a long option.")
                if st.button("SELL / CLOSE Virtual Position"):
                    selected_trade = next(t for t in open_trades if t["trade_id"] == selected_trade_id)
                    try:
                        exit_quote = market_data.fetch_full_market_quote(
                            token, str(selected_trade.get("symbol", ""))
                        )
                        exit_bid = safe_number(exit_quote.get("bid_price"))
                        exit_stamp = exit_quote.get("timestamp")
                        if exit_bid is None or exit_bid <= 0 or exit_stamp is None:
                            raise RuntimeError("Fresh best-bid quote or exchange timestamp is unavailable.")
                        if isinstance(exit_stamp, (int, float)):
                            exit_unit = "ms" if float(exit_stamp) > 1e11 else "s"
                            exit_time = pd.to_datetime(exit_stamp, unit=exit_unit, utc=True)
                        else:
                            exit_time = pd.to_datetime(exit_stamp, utc=True, errors="coerce")
                        if pd.isna(exit_time):
                            raise RuntimeError("Exchange quote timestamp is invalid.")
                        exit_time = exit_time.tz_convert(IST)
                        exit_age = (pd.Timestamp.now(tz=IST) - exit_time).total_seconds()
                        if exit_age < -10 or exit_age > 90:
                            raise RuntimeError(f"Best-bid quote is stale ({exit_age:.0f}s old).")
                        closed_trade = paper_engine.close_paper_trade(
                            selected_trade, exit_bid, exit_reason="MANUAL_VIRTUAL_SELL"
                        )
                        closed_trade["notes"] = (
                            str(closed_trade.get("notes", "")) +
                            f" | EXIT_EXECUTION=SIMULATED_AT_BID; bid={exit_bid}; "
                            f"exchange_time={exit_time.isoformat()}"
                        )
                        journal_engine.save_trade(closed_trade)
                        st.success(
                            f"Virtual SELL recorded for {selected_trade_id} at ₹{exit_bid:.2f}. "
                            f"Realised net P&L: ₹{float(closed_trade.get('net_pnl') or 0):,.2f}."
                        )
                        st.rerun()
                    except Exception as exit_error:
                        st.error(f"Virtual SELL not completed: {exit_error}. Position remains open.")
            csv_data = journal_engine.export_journal_csv()
            if csv_data:
                st.download_button("Download Trade Journal CSV", csv_data, "paper_trade_journal.csv", mime="text/csv")
        else:
            st.subheader("Virtual Account — Live Performance")
            acc1, acc2, acc3, acc4 = st.columns(4)
            acc1.metric("Available Virtual Cash", f"₹{initial_capital:,.2f}")
            acc2.metric("Open Investment", "₹0.00")
            acc3.metric("Realised + Unrealised P&L", "₹0.00")
            acc4.metric("Estimated Account Equity", f"₹{initial_capital:,.2f}")
            st.info("No paper trades recorded yet. The virtual account is ready for a safety-approved practice trade.")
    except Exception as ex:
        st.warning(f"Paper-trading / journal operation unavailable: {ex}")
else:
    st.warning("Paper-trading or journal module unavailable.")


# =========================================================
# 15. BACKTESTING
# =========================================================

st.header("11. Strategy Backtesting")

if backtest_engine is not None:
    st.caption("Runs a simplified historical test on the currently loaded index candles. Results are hypothetical, not a forecast.")
    if st.button("Run Strategy Backtest", use_container_width=True):
        if df is None or df.empty:
            st.warning("Load market candles first.")
        else:
            try:
                backtest = backtest_engine.run_backtest(
                    df, initial_capital=100000, risk_per_trade=1.0,
                    reward_risk=2.0, atr_multiplier=2.0,
                    brokerage_per_order=20, slippage_points=0.5, allow_short=True
                )
                profit_factor_value = backtest.get("profit_factor", 0)
                try:
                    profit_factor_value = float(profit_factor_value)
                except (TypeError, ValueError):
                    profit_factor_value = float("inf") if profit_factor_value == "Unlimited" else 0.0

                checks = {
                    "minimum_30_trades": backtest.get("total_trades", 0) >= 30,
                    "profit_factor_at_least_1_2": profit_factor_value >= 1.2,
                    "positive_net_profit": backtest.get("net_profit", 0) > 0,
                    "drawdown_at_most_10_percent": backtest.get("max_drawdown", float("inf")) <= 10000,
                }

                passed = all(checks.values())
                st.session_state["strategy_validation_report"] = {
                    "status": "PASS" if passed else "FAIL",
                    "market_index": index_name,
                    "last_candle_time": str(df["time"].iloc[-1]),
                    "checks": checks,
                    "message": "Historical strategy validation passed." if passed else "Historical strategy validation failed.",
                }

                if passed:
                    st.success("Strategy validation PASSED.")
                else:
                    failed = [name for name, result in checks.items() if not result]
                    st.warning("Strategy validation FAILED. Paper trading remains blocked: " + ", ".join(failed))
                b1, b2, b3, b4 = st.columns(4)
                b1.metric("Net P&L", f"₹{backtest['net_profit']:,.2f}")
                b2.metric("Return", f"{backtest['return_percent']:.2f}%")
                b3.metric("Trades", backtest["total_trades"])
                b4.metric("Win Rate", f"{backtest['win_rate']:.1f}%")
                st.metric("Maximum Drawdown", f"₹{backtest['max_drawdown']:,.2f}")
                if not backtest["equity_curve"].empty:
                    st.line_chart(backtest["equity_curve"].set_index("time")["equity"])
                if not backtest["trades"].empty:
                    st.dataframe(backtest["trades"], use_container_width=True, hide_index=True)
                st.info("Backtest assumptions: next-candle-open entry, stop-first if stop and target occur in one candle, configured brokerage and slippage. Taxes, exchange charges, impact and lot rules are not fully modelled.")
            except Exception as ex:
                st.warning(f"Backtest could not run: {ex}")
else:
    st.warning("Backtesting engine unavailable.")


# =========================================================
# 16. TRADE JOURNAL
# =========================================================

st.header("12. Trade Journal")

if journal_engine is not None:
    try:
        journal_engine.initialize_database()
        summary = journal_engine.get_journal_summary()
        j1, j2, j3, j4 = st.columns(4)
        j1.metric("Total Trades", summary.get("total_trades", 0))
        j2.metric("Open Trades", summary.get("open_trades", 0))
        j3.metric("Closed Trades", summary.get("closed_trades", 0))
        j4.metric("Realised Net P&L", f"₹{summary.get('net_pnl', 0):,.2f}")
        st.caption("Important: Streamlit Cloud local storage may be reset during rebuilds or environment replacement. Download the journal CSV regularly; this is not permanent cloud storage.")
    except Exception as ex:
        st.warning(f"Trade journal unavailable: {ex}")
else:
    st.warning("Trade journal module unavailable.")


# =========================================================
# 17. PERFORMANCE ANALYTICS
# =========================================================

st.header("13. Performance Analytics")

if performance_engine is not None and journal_engine is not None:
    try:
        all_journal_trades = journal_engine.get_all_trades()
        metrics = performance_engine.calculate_performance(all_journal_trades)
        p1, p2, p3, p4 = st.columns(4)
        p1.metric("Closed Trades", metrics.get("total_trades", 0))
        p2.metric("Strike Rate (Win Rate)", f"{metrics.get('win_rate', 0):.1f}%")
        p3.metric("Net Profit", f"₹{metrics.get('net_profit', 0):,.2f}")
        p4.metric("Profit Factor", f"{metrics.get('profit_factor', 0):.2f}")
    except Exception as ex:
        st.warning(f"Performance analytics unavailable: {ex}")
else:
    st.warning("Performance or journal module unavailable.")


# =========================================================
# 18. DATA QUALITY
# =========================================================

st.header("14. Data Quality Monitoring")

if df is not None and not df.empty:

    st.success(
        f"{len(df)} candles currently available."
    )

    if "time" in df.columns:

        latest_time = pd.to_datetime(
            df["time"].iloc[-1]
        )

        st.write(
            f"Latest candle timestamp: {latest_time}"
        )

    if quality_engine is not None:
        try:
            quality = quality_engine.check_data_quality(
                df, max_age_minutes=20, expected_interval_minutes=5,
                instrument_type="index"
            )
            st.metric(
                "Data Quality",
                f"{quality.get('status', 'UNKNOWN')} — {quality.get('score', 0)}/100"
            )
            st.caption(
                "For index candles this score checks timestamp and OHLC integrity. "
                "Index volume/OI are not mandatory fields; this score does not certify their availability."
            )
            for issue in quality.get("issues", []):
                st.warning(issue)
            for warning in quality.get("warnings", []):
                st.caption(warning)
        except Exception as ex:
            st.warning(f"Data-quality check unavailable: {ex}")

else:
    st.warning("No market data available for quality checks.")


# =========================================================
# 19. AUTOMATED VALIDATION AUDIT
# =========================================================

st.header("15. Automated Data Validation Audit")
st.caption("Read-only checks for candle integrity, freshness, futures calculations and missing data. This audit does not generate orders or guarantee trading signals.")



if audit_engine is None:
    st.error(
        "Automated validation engine is unavailable. "
        "Check automated_validation_engine.py."
    )
else:
    if st.button("Re-run Audit", use_container_width=True):
        try:
            audit_report = audit_engine.run_dashboard_audit(
                st.session_state.get("market_data", {}),
                st.session_state.get("futures_data", {}),
                selected_index=index_name
            )
            st.session_state["automated_audit_report"] = audit_report
        except Exception as audit_error:
            audit_report = None
            st.session_state["automated_audit_report"] = None
            st.error(
                "Automated audit could not complete safely "
                f"({audit_error.__class__.__name__}). "
                "Paper-trading approval remains blocked. Check app logs."
            )
    else:
        audit_report = st.session_state.get("automated_audit_report")

        if audit_report is None:
            try:
                audit_report = audit_engine.run_dashboard_audit(
                    st.session_state.get("market_data", {}),
                    st.session_state.get("futures_data", {}),
                    selected_index=index_name
                )
                st.session_state["automated_audit_report"] = audit_report
            except Exception as audit_error:
                audit_report = None
                st.session_state["automated_audit_report"] = None
                st.error(
                    "Automated audit could not complete safely "
                    f"({audit_error.__class__.__name__}). "
                    "Paper-trading approval remains blocked. Check app logs."
                )

    if audit_report:
        overall = audit_report.get("overall_status", "AMBER")

        if overall == "GREEN":
            st.success(
                "OVERALL AUDIT: GREEN — no blocking inconsistencies detected."
            )
        elif overall == "RED":
            st.error(
                "OVERALL AUDIT: RED — blocking data or calculation issues detected."
            )
        else:
            st.warning(
                "OVERALL AUDIT: AMBER — review warnings and unavailable fields."
            )

        st.caption(
            f"Audit generated: {audit_report.get('generated_at', 'Unavailable')} "
            "| Run again after fetching new data."
        )

        for report_name, report in audit_report.get("reports", {}).items():
            with st.expander(
                f"{report.get('status', 'UNKNOWN')} — {report_name} "
                f"| {report.get('score', 0)}/100",
                expanded=report.get("status") != "GREEN"
            ):
                for item in report.get("checks", []):
                    st.write("✓", item)
                for item in report.get("warnings", []):
                    st.warning(item)
                for item in report.get("issues", []):
                    st.error(item)
    else:
        st.info(
            "Fetch index candles and futures; the audit will run when data is available."
        )


# =========================================================
# 20. SAFETY NOTICE
# =========================================================

st.divider()

st.warning(
    """
    IMPORTANT:

    This dashboard is a read-only decision-support system.

    It does not place live orders.

    Market signals are not guarantees of profit.

    Prices can change rapidly. Options can lose their entire
    premium. Slippage, charges, liquidity and gaps can affect
    actual results.

    Verify all data and use broker-side risk protection.
    """
)

st.caption(
    "NIFTY Smart Trading Dashboard | "
    "Built with Streamlit and Upstox API"
)
