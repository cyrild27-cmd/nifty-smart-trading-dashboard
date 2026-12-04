import pandas as pd
import numpy as np


# =========================================
# BACKTESTING ENGINE
# =========================================

def safe_float(value):
    try:
        number = float(value)

        if not np.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


# =========================================
# 1. PREPARE HISTORICAL DATA
# =========================================

def prepare_backtest_data(df):

    if df is None or df.empty:
        raise ValueError("Historical candle data is empty.")

    data = df.copy()

    required = [
        "time",
        "open",
        "high",
        "low",
        "close"
    ]

    missing = [
        column for column in required
        if column not in data.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    data["time"] = pd.to_datetime(
        data["time"],
        errors="coerce"
    )

    for column in ["open", "high", "low", "close"]:
        data[column] = pd.to_numeric(
            data[column],
            errors="coerce"
        )

    data = data.dropna(
        subset=required
    )

    data = data.sort_values(
        "time"
    ).drop_duplicates(
        subset=["time"],
        keep="last"
    ).reset_index(drop=True)

    if len(data) < 220:
        raise ValueError(
            "At least 220 candles are required "
            "for EMA 200 analysis."
        )

    if (data[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("Prices must be positive.")

    return data


# =========================================
# 2. CALCULATE STRATEGY INDICATORS
# =========================================

def calculate_backtest_indicators(df):

    data = prepare_backtest_data(df)

    # Exponential moving averages
    data["ema9"] = data["close"].ewm(
        span=9,
        adjust=False
    ).mean()

    data["ema20"] = data["close"].ewm(
        span=20,
        adjust=False
    ).mean()

    data["ema50"] = data["close"].ewm(
        span=50,
        adjust=False
    ).mean()

    data["ema200"] = data["close"].ewm(
        span=200,
        adjust=False
    ).mean()

    # RSI 14
    delta = data["close"].diff()

    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)

    data["rsi14"] = 100 - (
        100 / (1 + rs)
    )

    # MACD
    ema12 = data["close"].ewm(
        span=12,
        adjust=False
    ).mean()

    ema26 = data["close"].ewm(
        span=26,
        adjust=False
    ).mean()

    data["macd"] = ema12 - ema26

    data["macd_signal"] = data["macd"].ewm(
        span=9,
        adjust=False
    ).mean()

    # Average True Range
    previous_close = data["close"].shift(1)

    true_range = pd.concat(
        [
            data["high"] - data["low"],
            (data["high"] - previous_close).abs(),
            (data["low"] - previous_close).abs()
        ],
        axis=1
    ).max(axis=1)

    data["atr14"] = true_range.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    return data


# =========================================
# 3. GENERATE STRATEGY SIGNALS
# =========================================

def generate_backtest_signals(
    df,
    allow_short=True
):

    data = calculate_backtest_indicators(df)

    # Bullish conditions
    bullish = (
        (data["ema9"] > data["ema20"])
        & (data["ema20"] > data["ema50"])
        & (data["close"] > data["ema200"])
        & (data["rsi14"] > 50)
        & (data["rsi14"] < 70)
        & (data["macd"] > data["macd_signal"])
    )

    # Bearish conditions
    bearish = (
        (data["ema9"] < data["ema20"])
        & (data["ema20"] < data["ema50"])
        & (data["close"] < data["ema200"])
        & (data["rsi14"] < 50)
        & (data["rsi14"] > 30)
        & (data["macd"] < data["macd_signal"])
    )

    data["signal"] = 0

    data.loc[bullish, "signal"] = 1

    if allow_short:
        data.loc[bearish, "signal"] = -1

    # Signal is evaluated at candle close.
    # Execution will happen at the next candle open.

    return data


# =========================================
# 4. RUN HISTORICAL BACKTEST
# =========================================

def run_backtest(
    df,
    initial_capital=100000,
    risk_per_trade=1.0,
    reward_risk=2.0,
    atr_multiplier=2.0,
    brokerage_per_order=20,
    slippage_points=0.5,
    allow_short=True
):

    capital = safe_float(initial_capital)
    risk_percent = safe_float(risk_per_trade)
    rr = safe_float(reward_risk)
    atr_mult = safe_float(atr_multiplier)
    brokerage = safe_float(brokerage_per_order)
    slippage = safe_float(slippage_points)

    if any(x is None for x in [
        capital,
        risk_percent,
        rr,
        atr_mult,
        brokerage,
        slippage
    ]):
        raise ValueError("Invalid backtesting settings.")

    if capital <= 0:
        raise ValueError("Initial capital must be positive.")

    if not 0 < risk_percent <= 100:
        raise ValueError(
            "Risk per trade must be between 0 and 100."
        )

    if rr <= 0 or atr_mult <= 0:
        raise ValueError(
            "Reward-risk and ATR multiplier must be positive."
        )

    if brokerage < 0 or slippage < 0:
        raise ValueError(
            "Costs cannot be negative."
        )

    data = generate_backtest_signals(
        df,
        allow_short=allow_short
    )

    trades = []
    equity_records = []

    equity = capital
    position = None

    # Begin after sufficient indicator history.
    start_index = 200

    for i in range(start_index, len(data)):

        row = data.iloc[i]

        previous = data.iloc[i - 1]

        current_time = row["time"]

        # ---------------------------------
        # CHECK EXISTING POSITION
        # ---------------------------------

        if position is not None:

            exit_price = None
            exit_reason = None

            direction = position["direction"]
            stop = position["stop_loss"]
            target = position["target"]

            if direction == 1:

                stop_hit = row["low"] <= stop
                target_hit = row["high"] >= target

            else:

                stop_hit = row["high"] >= stop
                target_hit = row["low"] <= target

            # Conservative assumption:
            # If both stop and target occur in
            # the same candle, assume stop first.

            if stop_hit:
                exit_price = stop
                exit_reason = "STOP LOSS"

            elif target_hit:
                exit_price = target
                exit_reason = "TARGET"

            # ---------------------------------
            # EXIT ON OPPOSITE SIGNAL
            # ---------------------------------

            elif (
                direction == 1
                and row["signal"] == -1
            ) or (
                direction == -1
                and row["signal"] == 1
            ):

                # Signal known at candle close.
                # Exit at that candle's close.

                exit_price = row["close"]
                exit_reason = "OPPOSITE SIGNAL"

            # ---------------------------------
            # CLOSE AT LAST CANDLE
            # ---------------------------------

            if i == len(data) - 1 and exit_price is None:

                exit_price = row["close"]
                exit_reason = "END OF DATA"

            # ---------------------------------
            # RECORD CLOSED TRADE
            # ---------------------------------

            if exit_price is not None:

                if direction == 1:
                    gross_pnl = (
                        exit_price - position["entry_price"]
                    ) * position["quantity"]

                else:
                    gross_pnl = (
                        position["entry_price"] - exit_price
                    ) * position["quantity"]

                total_costs = (
                    brokerage * 2
                    + slippage * position["quantity"] * 2
                )

                net_pnl = gross_pnl - total_costs

                equity += net_pnl

                trades.append({
                    "entry_time": position["entry_time"],
                    "exit_time": current_time,
                    "direction": (
                        "LONG" if direction == 1 else "SHORT"
                    ),
                    "entry_price": position["entry_price"],
                    "exit_price": exit_price,
                    "quantity": position["quantity"],
                    "stop_loss": position["stop_loss"],
                    "target": position["target"],
                    "gross_pnl": round(gross_pnl, 2),
                    "costs": round(total_costs, 2),
                    "net_pnl": round(net_pnl, 2),
                    "exit_reason": exit_reason,
                    "capital_after_trade": round(equity, 2)
                })

                position = None

        # ---------------------------------
        # OPEN NEW POSITION
        # ---------------------------------

        if position is None and i < len(data) - 1:

            signal = int(previous["signal"])

            if signal != 0:

                entry_price = safe_float(row["open"])
                atr = safe_float(previous["atr14"])

                if entry_price is not None and atr is not None:

                    stop_distance = atr * atr_mult

                    if stop_distance > 0:

                        risk_amount = (
                            equity * risk_percent / 100
                        )

                        risk_per_unit = (
                            stop_distance + slippage * 2
                        )

                        quantity = int(
                            risk_amount / risk_per_unit
                        )

                        # Do not use leverage or borrow capital.
                        # Quantity is limited by available capital.

                        quantity = min(
                            quantity,
                            int(equity / entry_price)
                        )

                        if quantity > 0:

                            if signal == 1:

                                stop = (
                                    entry_price - stop_distance
                                )

                                target = (
                                    entry_price + stop_distance * rr
                                )
                            else:
                                stop = (
                                    entry_price + stop_distance
                                )
                                target = (
                                    entry_price - stop_distance * rr
                                )

                            # Slippage is applied adversely on entry.
                            actual_entry = (
                                entry_price + slippage
                                if signal == 1
                                else entry_price - slippage
                            )

                            position = {
                                "direction": signal,
                                "entry_time": current_time,
                                "entry_price": actual_entry,
                                "quantity": quantity,
                                "stop_loss": stop,
                                "target": target
                            }

                            # The entry candle can also hit the stop or target.
                            # Use the conservative stop-first assumption if both occur.
                            entry_bar_stop = (
                                row["low"] <= stop if signal == 1
                                else row["high"] >= stop
                            )
                            entry_bar_target = (
                                row["high"] >= target if signal == 1
                                else row["low"] <= target
                            )
                            if entry_bar_stop or entry_bar_target:
                                same_bar_exit = stop if entry_bar_stop else target
                                if signal == 1:
                                    same_bar_gross = (same_bar_exit - actual_entry) * quantity
                                else:
                                    same_bar_gross = (actual_entry - same_bar_exit) * quantity
                                same_bar_costs = (
                                    brokerage * 2 + slippage * quantity * 2
                                )
                                same_bar_net = same_bar_gross - same_bar_costs
                                equity += same_bar_net
                                trades.append({
                                    "entry_time": current_time,
                                    "exit_time": current_time,
                                    "direction": "LONG" if signal == 1 else "SHORT",
                                    "entry_price": actual_entry,
                                    "exit_price": same_bar_exit,
                                    "quantity": quantity,
                                    "stop_loss": stop,
                                    "target": target,
                                    "gross_pnl": round(same_bar_gross, 2),
                                    "costs": round(same_bar_costs, 2),
                                    "net_pnl": round(same_bar_net, 2),
                                    "exit_reason": "STOP LOSS" if entry_bar_stop else "TARGET",
                                    "capital_after_trade": round(equity, 2)
                                })
                                position = None

        equity_records.append({
            "time": current_time,
            "equity": round(equity, 2)
        })

    equity_curve = pd.DataFrame(equity_records)

    if equity_curve.empty:
        equity_curve = pd.DataFrame([
            {"time": data.iloc[-1]["time"], "equity": equity}
        ])

    trades_df = pd.DataFrame(trades)

    if not trades_df.empty:
        wins = int((trades_df["net_pnl"] > 0).sum())
        losses = int((trades_df["net_pnl"] <= 0).sum())
        net_profit = float(trades_df["net_pnl"].sum())
        gross_profit = float(
            trades_df.loc[trades_df["net_pnl"] > 0, "net_pnl"].sum()
        )
        gross_loss = abs(float(
            trades_df.loc[trades_df["net_pnl"] < 0, "net_pnl"].sum()
        ))
        profit_factor = (
            gross_profit / gross_loss if gross_loss > 0
            else (float("inf") if gross_profit > 0 else 0.0)
        )
        win_rate = wins / len(trades_df) * 100
    else:
        wins = losses = 0
        net_profit = 0.0
        profit_factor = 0.0
        win_rate = 0.0

    running_peak = equity_curve["equity"].cummax()
    drawdown = equity_curve["equity"] - running_peak
    max_drawdown = abs(float(drawdown.min())) if len(drawdown) else 0.0

    return {
        "initial_capital": capital,
        "final_capital": round(equity, 2),
        "net_profit": round(net_profit, 2),
        "return_percent": round((equity - capital) / capital * 100, 2),
        "total_trades": len(trades_df),
        "winning_trades": wins,
        "losing_trades": losses,
        "win_rate": round(win_rate, 2),
        "profit_factor": (
            round(profit_factor, 2)
            if np.isfinite(profit_factor) else "Unlimited"
        ),
        "max_drawdown": round(max_drawdown, 2),
        "trades": trades_df,
        "equity_curve": equity_curve,
        "assumptions": {
            "execution": "Signal at prior candle close; entry at next candle open",
            "same_candle_stop_target": "Stop loss assumed first",
            "costs": "Configured brokerage and slippage included",
            "position_sizing": "Risk-based quantity, capped by available cash",
            "limitations": "Simplified backtest; excludes taxes, exchange fees, impact and instrument lot rules"
        }
    }


def calculate_backtest_metrics(result):
    """Return a compact metrics dictionary from run_backtest output."""
    if not isinstance(result, dict):
        raise ValueError("Backtest result must be a dictionary.")
    keys = [
        "initial_capital", "final_capital", "net_profit",
        "return_percent", "total_trades", "winning_trades",
        "losing_trades", "win_rate", "profit_factor", "max_drawdown"
    ]
    return {key: result.get(key) for key in keys}
