# Automated Validation Audit — Stage 2 add-on

## What it does
- Re-checks the data already loaded in the Streamlit session on every app rerun.
- Validates candle timestamps, OHLC completeness/relationships, duplicates and freshness.
- Treats cash-index volume/OI as not required; it explicitly directs users to futures for volume and VWAP validation.
- Checks futures price, volume, OI, VWAP, price/OI positioning label consistency, price-vs-VWAP label consistency, and underlying futures candle freshness/integrity.
- Displays GREEN / AMBER / RED and individual findings in the new **Automated Data Validation Audit** section.

## How to use
1. Deploy the files to the `repaired-build` branch, keeping `main` untouched.
2. Ensure Streamlit's main file remains `app_rebuilt.py`.
3. Enter the Upstox token locally in the dashboard; never share it.
4. Fetch NIFTY 50 and BANK NIFTY index candles, then fetch both futures.
5. Scroll to **15. Automated Data Validation Audit**. It runs automatically on each app rerun and refreshes after data is fetched again.

## Status meaning
- **GREEN**: no blocking issues or warnings detected in the available inputs.
- **AMBER**: incomplete/unavailable fields or non-blocking warnings require review.
- **RED**: blocking integrity or calculation inconsistency detected.

The score is an audit heuristic, not a probability of a correct market signal. Missing data is never fabricated. The audit is read-only and does not place orders. It does not certify option-chain logic or strategy profitability; those require separate dedicated tests and live validation.

## Files added/changed
- Added `automated_validation_engine.py`
- Added `test_automated_validation_engine.py`
- Updated `app_rebuilt.py` to display the automatically refreshed audit panel
- Added this guide
