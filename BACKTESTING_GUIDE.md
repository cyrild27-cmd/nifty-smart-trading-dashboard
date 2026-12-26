# Historical Backtesting tab

The Backtesting tab replays each of the seven Veteran Strategies against validated
Upstox historical index candles. It enters at the next candle open after a
closed-candle candidate, sizes a directional index-point proxy to a configurable
risk budget, applies ATR stop and a configurable reward multiple, and estimates
per-side fees and slippage. If stop and target both occur in one candle, stop
wins. Any remaining position is closed at the final available close.

Metrics include trade count, win rate, net P&L, profit factor, maximum drawdown,
average trade, average win/loss and ending equity. It can compare strategies on
the same selected instrument, timeframe, date range and cost assumptions.

## Important limits
- This is a directional index-point research proxy, not actual NIFTY/BANKNIFTY/
  SENSEX futures or CE/PE options trading. No lot size, margin, option premium,
  IV/Greeks, expiry decay, taxes or exchange-specific brokerage are modelled.
- Fee and slippage inputs are user assumptions, not verified broker tariffs.
- Strategy candidate rules are still research hypotheses. A full walk-forward
  evaluation with separate untouched test periods and regime-by-regime analysis
  is required before ranking or promoting any strategy.
- Historical results never guarantee future performance and do not enable paper
  execution or alter the live risk gate.
