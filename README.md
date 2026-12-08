# NIFTY Smart Trading Dashboard

A Streamlit + Upstox **read-only market-analysis and simulation dashboard**. It does not place live orders.

## Deployment entry point

For the rebuilt dashboard, set the Streamlit Community Cloud **Main file path** to:

`app_rebuilt.py`

Do not select `app.py` for the rebuilt deployment. `app.py` is retained as the older project file for reference/rollback.

## Setup

1. Keep `app_rebuilt.py`, all engine `.py` files, and `requirements.txt` together in the repository root.
2. In Streamlit Community Cloud, use the `repaired-build` branch and set Main file path to `app_rebuilt.py`.
3. Enter the Upstox access token only in the password field in the app sidebar. Never paste it into GitHub, chat, source code, or screenshots.
4. Select NIFTY 50 or BANK NIFTY and press **Fetch ... Market Data**.
5. Press **Fetch NIFTY and BANK NIFTY Futures** to load futures prices, contract/expiry details, futures volume, OI and futures VWAP.
6. Load option expiries and then fetch the option chain.

## Important data interpretation

- NIFTY 50 and BANK NIFTY index candles may not contain meaningful traded volume or open interest. The app therefore labels unavailable index volume rather than presenting a zero as a real traded-volume reading.
- Futures volume, open interest, OI change and VWAP are calculated from the selected futures contract candles. These are not index-candle values.
- A VWAP value is unavailable when valid volume is absent. The app must not invent one.
- Option-chain PCR, support/resistance OI levels and other calculations are analytical measures, not guaranteed predictions.
- A combined signal is conditional on recent data, multiple sources of evidence and a valid risk budget. If risk inputs are absent or exceed the budget, the result should remain WAIT / NO TRADE.

## Included engines

- `market_data.py` — Upstox historical/intraday candle retrieval and timestamp handling.
- `technical_analysis.py` — EMA, RSI, MACD, ATR, VWAP and Supertrend calculations.
- `futures_engine.py` — nearest unexpired futures contract, futures candles, VWAP, volume and OI positioning.
- `options_engine.py` — option expiries, option-chain parsing and option intelligence.
- `signal_engine.py` — evidence aggregation and data-freshness gate.
- `risk_engine.py` — position sizing and trade-risk calculations.
- `Market_Regime.py` — market-regime classification.
- `multi_timeframe_engine.py` — 5m, 15m, 30m and daily confirmation.
- `data_quality_engine.py` — candle quality and freshness checks.
- `Paper_trading.py` — simulated trade lifecycle and P&L; no live orders.
- `Backtesting_Engine.py` — simplified historical strategy test.
- `trade_journal.py` — SQLite paper-trade journal.
- `performance_engine.py` — performance statistics.

## Storage warning

The paper-trade journal uses a local SQLite database beside the application files. Streamlit Community Cloud local storage is not guaranteed to survive rebuilds, restarts, or replacement of the app environment. Export the journal CSV regularly. Do not treat this as permanent cloud backup.

## Backtesting limitations

The backtest is a simplified research tool. It uses next-candle-open entries, conservative stop-first handling when stop and target are both touched in a candle, and configurable brokerage/slippage estimates. It does not fully model taxes, exchange charges, liquidity, market impact, broker-specific order fills, options Greeks/decay, futures expiry/rollover, or contract lot constraints. Results are hypothetical and must not be interpreted as expected future returns.

## Requirements

Install dependencies from `requirements.txt`. The supported runtime is Python 3.11 (also configured in `runtime.txt` and the Codespaces container). The application uses Python 3.9+ features such as `zoneinfo`.

## Security

Never commit an Upstox access token. If a token has ever been committed to a public or shared repository, revoke it with Upstox and generate a new one.

## Module integrity and deployment

- `app_rebuilt.py` is the sole entry point for the repaired build. `app.py` is retained for reference and rollback.
- The `repaired-build` branch is the development and deployment branch until final acceptance. Keep `main` unchanged.
- Essential modules (market data, technical analysis, futures, options, signal, risk and chart engines) must load successfully. If one fails, the application stops rather than presenting combined intelligence as operational.
- Optional modules report their availability in the System integrity panel.
- Options expiry retrieval, chain retrieval, parsing and calculations are delegated to `options_engine.py`; the app handles presentation and session storage.

## December 2026 integration and chart/news update

- Combined Trading Intelligence now accepts the futures engine's direct result format and legacy wrapped formats.
- Options evaluation can read the stored option-chain dataframe and calculate aggregate PCR if the precomputed field is absent.
- Combined panel displays a compact availability status for Technical, Futures and Options engines.
- Index charts support 5-minute, 15-minute, 30-minute and Daily views. Where Plotly is installed, charts render as candlesticks with EMA overlays. Resampled views are derived from the loaded 5-minute candle history.
- Futures charts use candlesticks where OHLC data is available.
- Market News & Global Events uses Google News RSS search feeds. Headlines retain publisher attribution and original links. They are not trading signals and are not proof of market impact.
- Historical candle charts are not live WebSocket charts. News refresh is manual. No order placement is included.

Deploy `app_rebuilt.py` as the Streamlit main file. Install dependencies from `requirements.txt`.

## Stage 2 market-data reliability update (9 December 2026)

- The market-data fetch action now requests validated V3 candles and a separate Full Market Quotes V3 snapshot for the selected index.
- The latest-price tile prefers the quote snapshot and identifies its provider timestamp and local fetch time. If the quote request fails, validated candle data remains available and the failure is shown.
- Index volume/OI are not inferred from futures. Index VWAP is unavailable when the underlying index feed does not provide meaningful volume. Futures data is used for futures volume, OI and VWAP.
- Missing futures volume is not silently treated as zero; session VWAP is withheld if volume is incomplete or invalid.
- See `STAGE2_AUDIT_REPORT.md` for findings, test results and the remaining live-validation checklist.
