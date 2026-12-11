# Combined intelligence safety repair candidate

Standalone candidate replacement for `signal_engine.py` on `repaired-build`.
Not committed or deployed.

Repairs:
- `risk_ok` defaults to False (fail closed).
- Missing option OI is never filled with zero to create PCR.
- All three core streams (technical, futures, options) must be available.
- Futures signals below minimum percentage-change thresholds are neutral, not directional.
- Future candle timestamps fail freshness checks.
- Setup labels are review-only, not buy/sell orders.

Integration caveat: the app must explicitly pass a validated risk approval into `generate_signal`. Do not rely on the default for a trade approval. Validate the exact app call sites before integration.
Run: `python -m unittest -v`
