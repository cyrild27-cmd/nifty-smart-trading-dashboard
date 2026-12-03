import streamlit as st
import pandas as pd
import numpy as np
import requests
import importlib
from datetime import date
from zoneinfo import ZoneInfo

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
        st.warning(
            f"Module {module_name} could not be loaded: {ex}"
        )
        return None


market_data = load_module("market_data")
technical_engine = load_module("technical_analysis")
futures_engine = load_module("futures_engine")
options_engine = load_module("options_engine")
signal_engine = load_module("signal_engine")
risk_engine = load_module("risk_engine")
regime_engine = load_module("Market_Regime")
multi_engine = load_module("multi_timeframe_engine")
quality_engine = load_module("data_quality_engine")
paper_engine = load_module("Paper_trading")
backtest_engine = load_module("Backtesting_Engine")
journal_engine = load_module("trade_journal")
performance_engine = load_module("performance_engine")


# =========================================================
# 3. SESSION STATE
# =========================================================

defaults = {
    "market_data": {},
    "futures_data": {},
    "option_data": {},
    "last_fetch": {},
    "paper_trades": [],
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# =========================================================
# 4. SIDEBAR
# =========================================================

st.sidebar.title("Dashboard Controls")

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
    "Maximum Risk per Trade (₹)",
    min_value=100,
    value=7500,
    step=100
)

entry = st.sidebar.number_input(
    "Entry Premium (₹)",
    min_value=0.0,
    value=0.0,
    step=0.05
)

stop = st.sidebar.number_input(
    "Stop Loss Premium (₹)",
    min_value=0.0,
    value=0.0,
    step=0.05
)

target = st.sidebar.number_input(
    "Target Premium (₹)",
    min_value=0.0,
    value=0.0,
    step=0.05
)

quantity = st.sidebar.number_input(
    "Total Quantity",
    min_value=1,
    value=65
)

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

        st.session_state["last_fetch"][index_name] = (
            pd.Timestamp.now(tz=IST)
        )

        st.success(
            f"{index_name}: {len(df)} candles loaded."
        )

    except Exception as ex:
        show_error(f"Market data error: {ex}")


def get_latest(df, column):
    if df is None or df.empty or column not in df.columns:
        return None

    return safe_number(df.iloc[-1][column])


# =========================================================
# 6. MARKET OVERVIEW
# =========================================================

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

    col1, col2, col3, col4 = st.columns(4)

    with col1:
        show_metric("Latest Price", latest.get("close"))

    with col2:
        show_metric("Volume", latest.get("volume"))

    with col3:
        show_metric("RSI 14", latest.get("rsi14"))

    with col4:
        show_metric("VWAP", latest.get("vwap"))

    if "time" in df.columns:
        st.caption(
            f"Latest candle: {latest['time']}"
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

        st.subheader("Price and Indicator Chart")

        chart_df = df.copy()

        if "time" in chart_df.columns:
            chart_df = chart_df.set_index("time")

        st.line_chart(
            chart_df[
                ["close"] + [
                    c for c in indicator_columns
                    if c != "close"
                ]
            ]
        )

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

        for name in ["NIFTY", "BANKNIFTY"]:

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

        signal = analysis.get(
            "market_signal",
            analysis.get("signal", "Signal unavailable")
        )

        st.info(str(signal))

        chart = result.get(
            "data",
            analysis.get("data")
        )

        if isinstance(chart, pd.DataFrame) and not chart.empty:

            if "time" in chart.columns:
                chart = chart.set_index("time")

            columns = [
                c for c in ["close", "vwap"]
                if c in chart.columns
            ]

            if columns:
                st.line_chart(chart[columns])

else:
    st.info("Fetch futures data to view futures intelligence.")


# =========================================================
# 9. OPTIONS CHAIN
# =========================================================

st.header("4. Options Chain Intelligence")

option_index = st.selectbox(
    "Options Index",
    ["NIFTY 50", "BANK NIFTY"],
    key="options_index"
)

option_key = INDEX_KEYS[option_index]

if st.button(
    f"Load {option_index} Expiries",
    use_container_width=True
):

    if not token:
        st.warning("Enter your Upstox token first.")

    else:

        try:

            response = requests.get(
                "https://api.upstox.com/v2/option/contract",
                params={
                    "instrument_key": option_key
                },
                headers=get_headers(),
                timeout=20
            )

            response.raise_for_status()

            contracts = response.json().get("data", [])

            today = pd.Timestamp.now(tz=IST).date()

            expiries = set()

            for contract in contracts:

                raw = contract.get("expiry")

                if raw:

                    parsed = pd.to_datetime(
                        raw,
                        errors="coerce"
                    )

                    if pd.notna(parsed):

                        expiry_date = parsed.date()

                        if expiry_date >= today:
                            expiries.add(
                                expiry_date.isoformat()
                            )

            expiry_list = sorted(expiries)

            st.session_state[
                f"option_expiries_{option_index}"
            ] = expiry_list

            if expiry_list:
                st.success(
                    f"{len(expiry_list)} expiries loaded."
                )
            else:
                st.warning("No upcoming expiries found.")

        except Exception as ex:
            show_error(f"Expiry error: {ex}")


expiry_list = st.session_state.get(
    f"option_expiries_{option_index}",
    []
)

if expiry_list:

    selected_expiry = st.selectbox(
        "Select Expiry",
        expiry_list,
        key=f"expiry_{option_index}"
    )

    if st.button(
        "Fetch Option Chain",
        type="primary"
    ):

        try:

            response = requests.get(
                "https://api.upstox.com/v2/option/chain",
                params={
                    "instrument_key": option_key,
                    "expiry_date": selected_expiry
                },
                headers=get_headers(),
                timeout=20
            )

            response.raise_for_status()

            raw_rows = response.json().get("data", [])

            rows = []

            for item in raw_rows:

                ce = item.get("call_options") or {}
                pe = item.get("put_options") or {}

                cm = ce.get("market_data") or {}
                pm = pe.get("market_data") or {}

                cg = ce.get("option_greeks") or {}
                pg = pe.get("option_greeks") or {}

                rows.append({
                    "Strike": item.get("strike_price"),
                    "Spot": item.get("underlying_spot_price"),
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
                    "PCR": item.get("pcr")
                })

            if rows:

                option_df = pd.DataFrame(rows)

                for col in [
                    "Strike",
                    "CE OI",
                    "PE OI",
                    "CE Change OI",
                    "PE Change OI"
                ]:
                    option_df[col] = pd.to_numeric(
                        option_df[col],
                        errors="coerce"
                    )

                total_ce = option_df["CE OI"].sum()
                total_pe = option_df["PE OI"].sum()

                pcr = (
                    total_pe / total_ce
                    if total_ce > 0
                    else None
                )

                ce_valid = option_df.dropna(
                    subset=["CE OI", "Strike"]
                )

                pe_valid = option_df.dropna(
                    subset=["PE OI", "Strike"]
                )

                resistance = (
                    ce_valid.loc[
                        ce_valid["CE OI"].idxmax(),
                        "Strike"
                    ]
                    if not ce_valid.empty
                    and ce_valid["CE OI"].max() > 0
                    else None
                )

                support = (
                    pe_valid.loc[
                        pe_valid["PE OI"].idxmax(),
                        "Strike"
                    ]
                    if not pe_valid.empty
                    and pe_valid["PE OI"].max() > 0
                    else None
                )

                col1, col2, col3 = st.columns(3)

                with col1:
                    show_metric("Potential Support", support)

                with col2:
                    show_metric("Potential Resistance", resistance)

                with col3:
                    show_metric("Aggregate PCR", pcr)

                st.subheader("Complete Option Chain")

                st.dataframe(
                    option_df,
                    use_container_width=True,
                    hide_index=True
                )

                st.download_button(
                    "Download Option Chain CSV",
                    option_df.to_csv(index=False),
                    f"{option_index.replace(' ', '_')}_options.csv",
                    mime="text/csv"
                )

                st.session_state["option_data"][
                    option_index
                ] = {
                    "data": option_df,
                    "intelligence": {
                        "aggregate_pcr": pcr
                    }
                }

            else:
                st.warning("Empty option chain received.")

        except Exception as ex:
            show_error(f"Option-chain error: {ex}")

else:
    st.info("Load the expiry dates to continue.")


# =========================================================
# 10. MARKET REGIME
# =========================================================

st.header("5. Market Regime Detection")

if df is not None and not df.empty:

    if regime_engine is not None:

        try:

            regime = regime_engine.detect_market_regime(df)

            st.write("Market regime result:")

            st.json(regime)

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

st.header("6. Multi-Timeframe Confirmation")

if df is not None and not df.empty:

    if multi_engine is not None:

        st.info(
            "Multi-timeframe engine loaded. "
            "Its analysis interface will be connected "
            "after verification."
        )

    else:
        st.warning("Multi-timeframe module unavailable.")

else:
    st.info("Fetch market data first.")


# =========================================================
# 12. COMBINED TRADING SIGNAL
# =========================================================

st.header("7. Combined Trading Intelligence")

if df is not None and not df.empty:

    if signal_engine is not None:

        try:

            futures_result = futures_data.get(
                "NIFTY"
                if index_name == "NIFTY 50"
                else "BANKNIFTY"
            )

            option_result = st.session_state[
                "option_data"
            ].get(option_index)

            signal = signal_engine.generate_signal(
                df,
                futures_result=futures_result,
                options_result=option_result,
                risk_ok=True,
                max_data_age_minutes=20
            )

            if isinstance(signal, dict):

                label = signal.get(
                    "signal",
                    signal.get("decision", "WAIT")
                )

                st.subheader(str(label))

                st.json(signal)

            else:
                st.write(signal)

        except Exception as ex:
            st.warning(
                f"Signal calculation needs verification: {ex}"
            )

    else:
        st.warning("Signal engine is unavailable.")

else:
    st.info("Fetch market data first.")


# =========================================================
# 13. RISK MANAGEMENT
# =========================================================

st.header("8. Risk Management")

if entry > 0 and stop > 0:

    estimated_loss = max(
        0,
        entry - stop
    ) * quantity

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
        st.success("Estimated loss is within the configured risk limit.")

    if target > entry:

        reward = (target - entry) * quantity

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

    if risk_engine is not None:
        st.caption(
            "Risk engine loaded. Advanced position sizing "
            "will be connected after interface verification."
        )

else:
    st.info(
        "Enter entry and stop premiums in the sidebar "
        "to calculate estimated risk."
    )


# =========================================================
# 14. PAPER TRADING
# =========================================================

st.header("9. Paper Trading")

if paper_engine is not None:

    st.info(
        "Paper-trading engine detected. "
        "Trade creation and closure will be enabled "
        "after verifying its exact function arguments."
    )

else:
    st.warning("Paper-trading engine unavailable.")


# =========================================================
# 15. BACKTESTING
# =========================================================

st.header("10. Strategy Backtesting")

if backtest_engine is not None:

    st.info(
        "Backtesting engine detected. "
        "Historical strategy testing will be connected "
        "after verifying its function interface."
    )

else:
    st.warning("Backtesting engine unavailable.")


# =========================================================
# 16. TRADE JOURNAL
# =========================================================

st.header("11. Trade Journal")

if journal_engine is not None:

    st.info(
        "Trade journal module detected. "
        "Database and trade-record operations "
        "will be connected after verification."
    )

else:
    st.warning("Trade journal module unavailable.")


# =========================================================
# 17. PERFORMANCE ANALYTICS
# =========================================================

st.header("12. Performance Analytics")

if performance_engine is not None:

    st.info(
        "Performance engine detected. "
        "Trade statistics will be connected "
        "after journal integration."
    )

else:
    st.warning("Performance engine unavailable.")


# =========================================================
# 18. DATA QUALITY
# =========================================================

st.header("13. Data Quality Monitoring")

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

        st.info(
            "Data-quality engine detected. "
            "Detailed validation will be connected "
            "after interface verification."
        )

else:
    st.warning("No market data available for quality checks.")


# =========================================================
# 19. SAFETY NOTICE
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
