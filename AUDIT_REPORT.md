# NIFTY Smart Trading Dashboard — development audit

## Current build
This is a repaired development build for the separate `repaired-build` branch and `app_rebuilt.py` deployment. Keep the original `main` branch and original app unchanged until the rebuilt app has passed user-side checks.

## Previously completed checks
- Python syntax compilation: 15/15 Python files passed in the original repaired archive.
- Engine import and synthetic-data smoke checks were previously reported for the initial repaired build.
- Live Upstox API calls and live order placement were not tested or implemented.

## New Data Quality Engine correction
- The dashboard's Market Data section fetches NIFTY 50 / BANK NIFTY index candles. The Data Quality call now explicitly labels that dataset as `index`.
- Index volume and open interest are marked as not applicable for quality scoring; the report tells the user to use futures data for volume/OI analysis.
- Futures data can be checked separately with `instrument_type="futures"`; missing and zero futures volume/OI are reported.
- Gap checks only count large gaps between candles on the same date and within regular NSE session hours, avoiding overnight and weekend gaps.
- A stale-data warning is raised when the market session is open and the latest candle exceeds the configured age. Outside regular hours, the engine does not automatically call the last candle stale.
- The engine reports session status and latest candle timestamp.

## Tests run for this change
Synthetic test cases verified:
1. Index candles with zero volume/OI are not penalized for those fields.
2. Futures candles with zero volume/OI are explicitly reported.
3. Weekend/closed-session data is not automatically flagged stale.
4. Old data during an open session is flagged.
5. Overnight/weekend intervals are not counted as intraday missing-candle gaps.

These are software-behaviour tests using synthetic data, not proof of market-data correctness or trading profitability.

## Remaining limitations
- NSE holiday calendar is not embedded. A weekday market holiday is treated as outside-session only by the clock; the report avoids automatically penalizing closed hours but cannot certify whether a particular date was a holiday.
- No live Upstox API calls were made in this audit. Broker response variations, instrument discovery, actual data freshness and chart updates must be checked in the deployed app.
- A true live chart requires a tested streaming feed; historical candle refresh must not be labelled as live streaming.
- Streamlit UI has not been launched in this isolated test environment.
- Backtests and indicators are not guarantees of future results. Paper-trade and verify values in Upstox before relying on them.
