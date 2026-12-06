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
