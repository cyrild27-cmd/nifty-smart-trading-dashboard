# Cost-aware risk-engine repair prototype

This is a **standalone candidate**, not installed in the GitHub repository or Streamlit app.

## Confirmed defect addressed
The existing position-sizing function chose quantity using price risk and slippage, then added brokerage afterwards. That could produce an estimated loss above the configured risk budget.

## Candidate repair
- Reserve estimated brokerage before calculating lots.
- Round down to complete lots.
- Enforce quantity caps and whole-number lot sizes.
- Validate LONG/SHORT stop direction and finite numeric inputs.
- Return a `risk_ok` flag and separate market-risk / cost estimates.

## Important integration warning
The inspected `app_rebuilt.py` currently calculates its headline loss as `(entry - stop) * quantity`, assumes LONG, and labels it before charges. It does not yet use the full `calculate_trade_risk` output. Replacing `risk_engine.py` alone will therefore **not** complete the dashboard repair. The app UI and combined signal gate need a separate reviewed change.

## Tests
Run from this folder:
`python -m unittest -v`

The prototype does not place orders and must be paper-tested before any live decision-support use.
