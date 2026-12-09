# Stage 2 — Market Data Reliability and Upstox Integration

**Build under review:** Stage 1 audited source archive  
**Development branch:** `repaired-build`  
**Application entry point:** `app_rebuilt.py`  
**Audit date:** 9 December 2026  
**Scope:** offline source audit, official Upstox API contract review, mocked API tests. No user token was used.

## Executive result

Stage 2 is **in progress**. The first source-level correction package adds a separate Upstox Full Market Quotes V3 snapshot alongside V3 candle retrieval, strengthens candle validation, preserves missing values, and corrects a futures-expiry timestamp parsing defect. These changes have been tested with mocked API responses. They have **not** yet been validated against the user's authenticated Upstox account or a live market session.

## Findings and corrections

| ID | Finding | Risk | Action in this build | Status |
|---|---|---|---|---|
| MD-01 | Index candles were the only displayed price source; no separate quote snapshot was used to cross-check the latest price. | Latest price could be confused with last completed candle close. | Added `fetch_full_market_quote()` using Upstox Full Market Quotes V3; app fetches it alongside candles and displays provider/fetch timestamps. Candle history remains available if quote fetch fails. | Corrected; mocked test passed |
| MD-02 | Candle rows were accepted with little structural/OHLC validation; malformed rows could disrupt parsing. | Invalid or duplicate rows could contaminate indicators and charts. | Added row-shape checks, numeric coercion, timestamp normalization to IST, duplicate removal, OHLC consistency checks and diagnostics in `DataFrame.attrs`. | Corrected; mocked tests passed |
| MD-03 | Missing volume/OI values were not consistently distinguished from numeric zero in downstream calculations. | False zero readings or understated VWAP. | Candle parser preserves missing volume/OI as null. Futures VWAP now becomes unavailable if any session volume is missing or negative; it is also unavailable when total volume is zero. | Corrected; regression tests passed |
| MD-04 | Futures contract expiry parsing assumed a string/date. Upstox instrument master examples encode expiry as Unix milliseconds. | Numeric millisecond timestamps parsed with pandas' default nanosecond unit can become 1970 dates and corrupt nearest-contract selection. | Added explicit millisecond epoch handling while retaining string-date support. | Corrected; regression test passed |
| MD-05 | Index data-quality score could read 100/100 while index volume and VWAP were unavailable. | User could interpret score as completeness of every data field. | Added an explicit UI explanation that the index score checks timestamp/OHLC integrity and does not certify volume/OI availability. | Corrected in UI |
| MD-06 | Existing app did not identify whether the latest price came from a quote snapshot or a candle close. | Ambiguous source/timing. | Latest Price now prefers quote `last_price`, labels its source, and falls back to the latest validated candle close if quote is unavailable. | Corrected in UI |

## Important data interpretation

- NIFTY 50 and BANK NIFTY index candles are OHLC data. Index volume and OI are not assumed to be meaningful; the dashboard must not manufacture them.
- Futures candles remain the source for traded volume, open interest and futures VWAP.
- A missing futures volume value is not zero. A VWAP calculated while session volume is missing is withheld.
- The quote snapshot is a point-in-time response when the user presses the market-data fetch button. It is **not** a continuous WebSocket stream.
- The dashboard must show the provider timestamp and local fetch time separately.

## Timestamp item requiring live verification

The user's reported latest five-minute candle timestamp was `2026-12-08 15:35:00+05:30` after the market had closed. Upstox V3 documentation describes candle timestamps as the start time of the candle. Therefore 15:35 is outside the normal NSE cash-session boundary and must **not** be accepted as the final regular-session candle without examining the raw provider response and confirming interval-label semantics. This remains a live-validation item; no timestamp has been manually shifted or rewritten.

## Automated verification

Commands run from the project root:

```bash
python -m compileall -q .
python -m pytest -q
```

Result: **26 tests passed**. New tests cover candle parsing, duplicate handling, missing-volume preservation, invalid OHLC rejection, mocked V3 candle calls, mocked V3 quote parsing, missing-token rejection, futures VWAP safeguards and millisecond futures expiry parsing.

## Additional correction after initial live dashboard review

The initial Stage 2 source calculated `price_change`, `oi_change`, and `oi_change_percent` inside `futures_engine.py`, but `app_rebuilt.py` displayed only price, VWAP, volume, OI and the interpretation label. This made the evidence behind LONG BUILD-UP / SHORT BUILD-UP invisible to the user. The dashboard now displays signed Price Change, Price Change %, OI Change and OI Change % for each futures contract. Price Change % is calculated against the previous available candle close; OI change percentages are calculated only when both OI readings are valid and positive. Missing values remain labelled `Unavailable`. A regression test verifies the change calculations and LONG BUILD-UP classification.

## Outstanding Stage 2 work

1. Validate the actual Upstox quote and candle response fields using the user's locally entered token; no token is requested in chat.
2. Compare quote `last_price`, quote timestamp, `last_trade_time`, and latest candle close/time during a live session and after market close.
3. Verify NIFTY 50 and BANK NIFTY instrument keys and data availability independently.
4. Verify futures contract search result expiry, instrument key, underlying symbol and nearest-expiry selection against current Upstox results.
5. Verify option expiry/chain contracts and quote freshness, including missing OI versus genuine zero OI.
6. Add exchange market-status/holiday-aware freshness checks; current quality logic uses weekdays and session hours, not a complete NSE holiday calendar.
7. Decide whether a WebSocket feed is needed for continuous streaming. The present build intentionally uses an on-demand quote snapshot and historical/intraday candle APIs to avoid excessive polling.
8. Validate on Streamlit Cloud and desktop/mobile layouts after deployment.

## Official Upstox references reviewed

- Historical Candle Data V3: https://upstox.com/developer/api-documentation/v3/get-historical-candle-data/
- Intraday Candle Data V3: https://upstox.com/developer/api-documentation/v3/get-intra-day-candle-data/
- Full Market Quotes V3: https://upstox.com/developer/api-documentation/get-full-market-quote-v3/
- Market Data Feed V3: https://upstox.com/developer/api-documentation/v3/get-market-data-feed/
- Instrument Search: https://upstox.com/developer/api-documentation/instrument-search/
- Instruments master: https://upstox.com/developer/api-documentation/instruments/

## Sign-off

**Stage 2 status: PARTIAL PASS — source-level corrections implemented and offline regression suite passed. Live Upstox validation and exchange-session timestamp verification remain open.**

Keep the original `main` branch untouched. Deploy/test only from `repaired-build` with `app_rebuilt.py` as the main file.

## Follow-up source corrections completed (9 December 2026)

A second offline review identified two additional option-data reliability gaps and corrected them:

| ID | Finding | Correction | Verification |
|---|---|---|---|
| OPT-01 | Option expiry parsing assumed a date-like string. Numeric epoch-millisecond expiry values could be misread. | Added explicit epoch-millisecond and ISO/date parsing, rejecting invalid values. | `test_option_expiry_parses_epoch_milliseconds` and ISO-date test pass. |
| OPT-02 | Missing/invalid CE or PE OI values were filled as zero during aggregate PCR and max-pain calculations. | Missing or negative OI is no longer treated as zero. Aggregate PCR and max pain are withheld unless both sides have complete valid OI coverage. Coverage flags are returned. | Missing-OI regression test passes; complete-OI calculation test passes. |

### Follow-up verification

- `python -m compileall -q .` — passed.
- `python -m pytest -q` — **31 passed**.
- The new tests specifically cover option expiry epoch-millisecond parsing and missing-OI handling.

### Still open — live or exchange-calendar validation

1. Confirm actual quote/candle timestamps, especially the reported 15:35 timestamp, against raw Upstox responses during and after a live session.
2. Confirm why the deployed dashboard displayed Price Change % as unavailable while the audited source contains the calculation and UI mapping. The current source-level unit test proves the calculation for valid adjacent candles, but not the deployed app's actual response path.
3. Confirm futures contract search results, expiry and instrument keys against live Upstox data.
4. Confirm option contract/chain responses and quote freshness using the user's locally held token.
5. Add/verify an authoritative NSE holiday calendar before using weekday-based freshness as a definitive exchange-open signal. Until then, the dashboard must treat calendar status as an approximation and avoid declaring stale data solely because an expected weekday session has no candles.
6. Verify deployment on Streamlit Cloud and layout on PC/Android.

**Status remains PARTIAL PASS.** Offline source corrections and tests pass; no authenticated live API, exchange-calendar or deployment sign-off is claimed.
