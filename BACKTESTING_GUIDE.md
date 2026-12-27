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


## Three-fold walk-forward validation

The dashboard's **RUN THREE-FOLD WALK-FORWARD VALIDATION** control evaluates the fixed `trend_pullback` index-direction strategy over three sequential forward windows. Each window has an expanding historical context for indicator warm-up, but trades are permitted only inside that window. Strategy parameters are fixed before evaluation; the windows are not used to optimise parameters.

The predeclared research thresholds are at least 15 closed trades overall, at least one closed trade in every forward window, positive aggregate net P&L, profit factor of at least 1.20, and maximum drawdown no greater than 10%. These thresholds are research filters, not proof of a durable edge. A PASS never changes `approved=False` and never approves paper options.

The replay applies estimated fees and slippage to an index-point proxy, checks the entry candle for stop/target touches, resolves same-candle stop/target ambiguity in favour of the stop, and models adverse gaps through a stop at the next candle open. It still does not simulate actual option contracts, lot sizes, option bid/ask execution, IV/Greeks, expiry decay, taxes, or broker-specific costs. Historical candles and these simplified assumptions can produce misleading results; inspect each fold and repeat across different market regimes before drawing conclusions.
