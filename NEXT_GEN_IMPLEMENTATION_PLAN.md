# Next Generation Indian Market Trading Intelligence

## Protected baseline
- Repository: cyrild27-cmd/nifty-smart-trading-dashboard
- Reference branch: repair-review
- Entry point to preserve: app_rebuilt.py
- Development branch: next-gen-development
- Baseline commit: c252f18af2cf03429ea8d3fc5e2035f1d9addc19

## Product scope
NSE + BSE multi-index monitoring, seven-engine analysis, live paper trading, strict capital protection, and a responsive website-style terminal. No live order placement.

## Data-source policy
1. Upstox Market Data Feed V3 WebSocket is the primary private-use stream where the user's account has permission.
2. Upstox REST provides instrument masters, option contracts, historical candles and recovery snapshots.
3. NSE/BSE data is used only under applicable exchange/vendor permissions. Do not scrape or assume unrestricted real-time access.
4. Every value carries source, exchange timestamp, receive timestamp and freshness status.
5. Missing volume/OI/depth remains unknown, never fabricated as zero.
6. Resolve keys and derivative eligibility from current instrument masters/contracts; never guess keys, expiries or lot sizes.

## Architecture
- market_universe.py: canonical index registry and fail-closed instrument/derivative resolution.
- market_data.py: existing validated REST adapter, evolved behind a provider interface.
- market_stream/: WebSocket lifecycle, subscriptions, protobuf decoder, reconnect/backoff and tick cache.
- engines/: existing seven analytical responsibilities using a common market context.
- paper/: quote-aware simulator, portfolio ledger, risk checks, stop/target monitor and journal.
- ui/: responsive Streamlit terminal; app_rebuilt.py remains deployment entry point until migration is validated.

## Index rollout
A: NIFTY 50 and BANK NIFTY regression; SENSEX only after current BSE instrument-master resolution.
B: FINNIFTY and MIDCPNIFTY after instrument and derivative verification.
C: NIFTY NEXT 50 and sector indices for monitoring; derivatives only where verified contracts exist.
D: broader indices and India VIX.

## Paper-trading execution rules
- Long option entry simulated at best ask; exit at best bid.
- Reject missing, crossed, zero-size or stale two-sided quotes.
- Apply configurable slippage and transparent estimated charges.
- Validate expiry, lot size, quantity multiple, capital and per-trade risk.
- Persist trade ledger and equity history; monitor exits only from fresh quotes.
- On feed disconnect/stale quotes, disable new entries and display a prominent warning. Never invent fills.
- No broker order placement endpoints or live-order buttons.

## Signal and risk policy
- Seven engines return evidence, timestamps, data quality and explicit unavailable states.
- Coordinator distinguishes BUY CE, BUY PE, WATCH and NO TRADE.
- Direction changes require independently confirmed reversal evidence.
- Confidence scores are not probabilities until calibrated out of sample.
- The user's 1:3 risk/reward preference is a configurable research template, not a guarantee.

## UI navigation
PRE-MARKET | MARKETS | PLAYBOOK | TRADE/PAPER | FLOW | OPTIONS/GREEKS | SCANNER | REVIEW/JOURNAL | GUARDIAN/SETTINGS

## Delivery gates
1. Complete source/import/dependency audit and document current CI failures.
2. Add registry and unit tests; preserve existing instrument behaviour.
3. Implement provider abstraction and V3 streaming adapter with mock-driven tests.
4. Build cross-index cache and freshness controls.
5. Integrate existing engines through common context; fix missing-data semantics.
6. Implement quote-side-aware paper fills and durable ledger tests.
7. Introduce navigation and responsive UI.
8. Run tests, security checks, simulated-feed tests and Streamlit smoke test.
9. Release only after green checks and manual Upstox verification.

## Constraints
- A commit does not prove live broker connectivity; a valid token and market session are required.
- NSE/BSE real-time distribution may require exchange licensing or authorised vendors. Follow Upstox private-use API terms.
- Backtests and paper-trading results do not guarantee future returns.
