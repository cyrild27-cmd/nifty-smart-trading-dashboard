# Veteran Strategy Research — Indian Index Markets

This tab implements transparent *research archetypes*, not a claim that a single
trader or strategy is best. Public interviews and educational material informed
the candidate methods:

- Multi-timeframe horizontal support/resistance and pullback entries:
  Naresh Nambisan (Moneycontrol interview).
- VWAP, SuperTrend, Parabolic SAR, RSI exits and price/OI confirmation:
  Sivakumar Jayachandran (Moneycontrol interview).
- Trend-following and mean-reversion as distinct systems, with small fixed
  risk per trade: Vivek Gadodia (Moneycontrol interview).
- Directional bearish trading and defined-risk bullish option structures:
  Sachin Saluja (ETMarkets interview).
- Breakout/pivot trading with trailing stops rather than assuming a fixed
  target: Zerodha Z-Connect trader interview.

## Implemented candidates

1. Bullish multi-timeframe trend pullback.
2. Bullish VWAP reclaim with volume/momentum confirmation.
3. Bullish opening-range breakout.
4. Bullish 20-candle range breakout.
5. Bearish multi-timeframe trend pullback.
6. Bearish VWAP rejection with volume/momentum confirmation.
7. Bearish opening-range breakdown.
8. Bearish 20-candle range breakdown.

Each setup scores five explicit conditions. Four confirmations produce a
*CANDIDATE* label. The latest potentially-forming candle is excluded. Missing
volume or indicators cannot count as confirmation.

## Critical limitations

- Signals are for the underlying index direction, not option-premium returns.
- This implementation is a transparent signal screen, not a performance ranking
  or profitability claim. The current out-of-sample replay validates only the
  existing EMA/SuperTrend baseline and does not validate these candidates.
- No strategy can pass the paper execution risk gate through this tab.
- Before ranking or promoting a strategy, add independent walk-forward testing
  over multiple market regimes, realistic bid/ask spread, brokerage, taxes,
  slippage, expiry/IV/Greeks for options, and drawdown/robustness checks.
- Historical results do not guarantee future performance.

## Public references

- Naresh Nambisan, Moneycontrol:
  https://www.moneycontrol.com/news/business/markets/naresh-nambisan-catching-falling-knives-to-trade-for-a-living-4254171.html
- Sivakumar Jayachandran, Moneycontrol:
  https://www.moneycontrol.com/news/business/markets/sivakumar-jayachandran-journey-of-a-bpo-employee-to-a-star-trader-4499481.html
- Vivek Gadodia, Moneycontrol:
  https://www.moneycontrol.com/news/business/markets/vivek-gadodia-from-system-analyst-to-market-wizard-3627021.html
- Sachin Saluja, Economic Times:
  https://economictimes.indiatimes.com/markets/expert-view/etmarkets-trade-talk-this-jalandhar-ca-turned-option-trader-and-made-most-money-in-bearish-moves/articleshow/100398199.cms
- Breakout/pivot trader interview, Zerodha Z-Connect:
  https://zerodha.com/z-connect/winners/mr-consistent-returning-incredible-returns
