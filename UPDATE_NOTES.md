# Update notes — Combined Intelligence, Charts and News

## Corrected integration paths
- Futures engine returns its analysis fields at the top level; evaluator now reads that structure and also supports nested legacy structures.
- Options evaluator reads the aggregate PCR stored in `intelligence`, and can fall back to CE/PE OI columns in the stored dataframe.
- Combined section selects futures and options data for the active Trading Index and reports each engine's availability.

## Added chart capability
- Index candlestick chart with EMA 9/20/50/200 overlays where columns exist.
- Selectable 5-minute, 15-minute, 30-minute and Daily display intervals. Higher intervals are resampled from the loaded 5-minute candles.
- Futures candlestick charts where OHLC data exists.
- These are historical Upstox candle charts, not true live streaming. WebSocket streaming is not included in this update.

## Added news feed
- Google News RSS searches for Indian markets, RBI/economy, global markets, crude/currency/commodities.
- Displays headline, publisher, publication timestamp, category and original report link.
- Manual refresh; no automatic BUY/SELL interpretation. Verify each report and market reaction independently.
- A verified upcoming-events calendar is not yet included; dates must not be guessed.

## Validation performed
- Python compilation (`py_compile`) passed for all project Python modules.
- Integration unit tests cover direct futures result format, options dataframe PCR fallback, and all-three-engine availability.
- Live Upstox API, Streamlit Cloud deployment, Plotly rendering on Android, and RSS network access have not been tested from this build environment. User should test after deployment.


## Candlestick chart visibility update (7 December 2026)
- Added `chart_engine.py` to validate OHLC rows and build a responsive Plotly candlestick chart.
- Updated `app_rebuilt.py` to use the chart engine, default to 80 candles for improved mobile readability, and allow 60/80/120/180 candles.
- Added explicit bullish/bearish candle body fills and stronger wick outlines.
- Added chart diagnostics showing valid candles, invalid OHLC rows, and the number of candles with non-zero open-close bodies.
- Source OHLC prices are never altered to make candles look larger. Doji candles remain genuine doji candles.
- Added automated chart-engine tests.
- Verification: Python compilation passed; 10 automated tests passed. No live Upstox calls or Streamlit browser rendering were tested in this environment.

## Stage 2 — Upstox market-data reliability (9 December 2026)
- Added Upstox Full Market Quotes V3 snapshot retrieval for the selected index. It is fetched alongside historical/intraday candles when the user presses the market-data button.
- Latest Price now prefers the quote snapshot and clearly labels the source; it falls back to the latest validated candle close if the quote call fails.
- Displayed provider quote timestamp, last-trade timestamp, local fetch time and candle-validation diagnostics.
- Strengthened V3 candle parsing: row shape, timestamp, numeric OHLC, invalid high/low relationships and duplicate timestamps are checked. Missing volume/OI remain missing.
- Futures VWAP is withheld if session volume is missing/negative or the valid total is zero; missing latest futures volume remains unavailable rather than being changed to zero.
- Fixed nearest futures contract expiry parsing for Unix-millisecond values as well as string dates.
- Clarified that index data-quality score measures timestamp/OHLC integrity and does not certify index volume/OI availability.
- Verification: compileall passed; 26 automated tests passed, including mocked Upstox quote/candle API tests. No live Upstox token or live session was used.
- Open validation: quote/candle cross-check against authenticated Upstox data, reported 15:35 candle timestamp, NSE holiday-aware freshness, current futures/options contract metadata and Streamlit Cloud deployment.
