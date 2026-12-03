import pandas as pd
import numpy as np


# ==========================================================
# PERFORMANCE ENGINE
# ==========================================================

def prepare_trades(trades):

    if trades is None:
        return pd.DataFrame()

    if isinstance(trades, pd.DataFrame):
        df = trades.copy()

    else:
        df = pd.DataFrame(trades)

    if df.empty:
        return df

    # Identify available P&L column

    pnl_column = None

    for col in ["net_pnl", "pnl", "profit_loss"]:

        if col in df.columns:
            pnl_column = col
            break

    if pnl_column is None:
        raise ValueError(
            "No P&L column found in trade data."
        )

    df["net_pnl"] = pd.to_numeric(
        df[pnl_column],
        errors="coerce"
    )

    df = df.dropna(subset=["net_pnl"])

    # Identify trade direction

    if "side" in df.columns:

        df["side"] = (
            df["side"]
            .astype(str)
            .str.upper()
        )

    elif "direction" in df.columns:

        df["side"] = (
            df["direction"]
            .astype(str)
            .str.upper()
        )

    else:

        df["side"] = "UNKNOWN"

    # Identify exit time

    if "exit_time" in df.columns:

        df["exit_time"] = pd.to_datetime(
            df["exit_time"],
            errors="coerce"
        )

    elif "closed_at" in df.columns:

        df["exit_time"] = pd.to_datetime(
            df["closed_at"],
            errors="coerce"
        )

    return df.reset_index(drop=True)


# ==========================================================
# WINNING AND LOSING STREAKS
# ==========================================================

def calculate_streaks(pnl_values):

    current_win_streak = 0
    current_loss_streak = 0

    maximum_win_streak = 0
    maximum_loss_streak = 0

    for pnl in pnl_values:

        if pnl > 0:

            current_win_streak += 1
            current_loss_streak = 0

        elif pnl < 0:

            current_loss_streak += 1
            current_win_streak = 0

        else:

            current_win_streak = 0
            current_loss_streak = 0

        maximum_win_streak = max(
            maximum_win_streak,
            current_win_streak
        )

        maximum_loss_streak = max(
            maximum_loss_streak,
            current_loss_streak
        )

    return {
        "maximum_winning_streak": maximum_win_streak,
        "maximum_losing_streak": maximum_loss_streak,
        "current_winning_streak": current_win_streak,
        "current_losing_streak": current_loss_streak
    }


# ==========================================================
# DRAWDOWN CALCULATION
# ==========================================================

def calculate_drawdown(pnl_values):

    if len(pnl_values) == 0:
        return {
            "maximum_drawdown": 0,
            "maximum_drawdown_percent": 0
        }

    equity = pd.Series(
        pnl_values,
        dtype=float
    ).cumsum()

    equity = pd.concat([
        pd.Series([0.0]),
        equity.reset_index(drop=True)
    ], ignore_index=True)

    peak = equity.cummax()

    drawdown = peak - equity

    maximum_drawdown = float(
        drawdown.max()
    )

    drawdown_percent = (
        drawdown / peak.replace(0, np.nan)
    ) * 100

    maximum_drawdown_percent = float(
        drawdown_percent.max()
    ) if drawdown_percent.notna().any() else 0

    return {
        "maximum_drawdown": round(
            maximum_drawdown, 2
        ),
        "maximum_drawdown_percent": round(
            maximum_drawdown_percent, 2
        )
    }


# ==========================================================
# MAIN PERFORMANCE ANALYSIS
# ==========================================================

def calculate_performance(trades):

    df = prepare_trades(trades)

    if df.empty:

        return {
            "total_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "breakeven_trades": 0,
            "win_rate": 0,
            "net_profit": 0,
            "gross_profit": 0,
            "gross_loss": 0,
            "profit_factor": 0,
            "average_win": 0,
            "average_loss": 0,
            "expectancy": 0,
            "maximum_drawdown": 0,
            "maximum_drawdown_percent": 0,
            "streaks": {},
            "long_performance": {},
            "short_performance": {}
        }

    # Use closed trades only when status is available

    if "status" in df.columns:

        closed = df[
            df["status"].astype(str).str.upper().isin(
                ["CLOSED", "COMPLETE", "COMPLETED"]
            )
        ].copy()

        if not closed.empty:
            df = closed

    pnl = df["net_pnl"]

    total_trades = len(df)

    wins = pnl[pnl > 0]

    losses = pnl[pnl < 0]

    breakeven = pnl[pnl == 0]

    winning_trades = len(wins)

    losing_trades = len(losses)

    breakeven_trades = len(breakeven)

    win_rate = (
        winning_trades / total_trades * 100
        if total_trades > 0 else 0
    )

    gross_profit = float(wins.sum())

    gross_loss = float(abs(losses.sum()))

    net_profit = float(pnl.sum())

    profit_factor = (
        gross_profit / gross_loss
        if gross_loss > 0
        else float("inf") if gross_profit > 0
        else 0
    )

    average_win = (
        float(wins.mean())
        if winning_trades > 0 else 0
    )

    average_loss = (
        float(abs(losses.mean()))
        if losing_trades > 0 else 0
    )

    expectancy = (
        net_profit / total_trades
        if total_trades > 0 else 0
    )

    drawdown = calculate_drawdown(
        pnl.tolist()
    )

    streaks = calculate_streaks(
        pnl.tolist()
    )

    # ------------------------------------------------------
    # LONG PERFORMANCE
    # ------------------------------------------------------

    long_trades = df[
        df["side"].isin(["LONG", "BUY"])
    ]

    long_profit = float(
        long_trades["net_pnl"].sum()
    )

    # ------------------------------------------------------
    # SHORT PERFORMANCE
    # ------------------------------------------------------

    short_trades = df[
        df["side"].isin(["SHORT", "SELL"])
    ]

    short_profit = float(
        short_trades["net_pnl"].sum()
    )

    return {

        "total_trades": total_trades,

        "winning_trades": winning_trades,

        "losing_trades": losing_trades,

        "breakeven_trades": breakeven_trades,

        "win_rate": round(win_rate, 2),

        "net_profit": round(net_profit, 2),

        "gross_profit": round(gross_profit, 2),

        "gross_loss": round(gross_loss, 2),

        "profit_factor": (
            round(profit_factor, 2)
            if np.isfinite(profit_factor)
            else "Infinite"
        ),

        "average_win": round(average_win, 2),

        "average_loss": round(average_loss, 2),

        "expectancy": round(expectancy, 2),

        "maximum_drawdown": drawdown[
            "maximum_drawdown"
        ],

        "maximum_drawdown_percent": drawdown[
            "maximum_drawdown_percent"
        ],

        "streaks": streaks,

        "long_performance": {
            "trades": len(long_trades),
            "net_profit": round(long_profit, 2)
        },

        "short_performance": {
            "trades": len(short_trades),
            "net_profit": round(short_profit, 2)
        }

    }


# ==========================================================
# DAILY PERFORMANCE
# ==========================================================

def calculate_daily_performance(trades):

    df = prepare_trades(trades)

    if df.empty or "exit_time" not in df.columns:

        return pd.DataFrame(
            columns=["date", "trades", "net_profit"]
        )

    df = df.dropna(subset=["exit_time"])

    if df.empty:

        return pd.DataFrame(
            columns=["date", "trades", "net_profit"]
        )

    df["date"] = df["exit_time"].dt.date

    daily = df.groupby("date").agg(
        trades=("net_pnl", "count"),
        net_profit=("net_pnl", "sum")
    ).reset_index()

    daily["net_profit"] = daily[
        "net_profit"
    ].round(2)

    return daily


# ==========================================================
# PERFORMANCE SUMMARY
# ==========================================================

def get_performance_summary(metrics):

    if not metrics:

        return "PERFORMANCE DATA UNAVAILABLE"

    return (
        f"Trades: {metrics.get('total_trades', 0)} | "
        f"Win Rate: {metrics.get('win_rate', 0)}% | "
        f"Net P&L: ₹{metrics.get('net_profit', 0)} | "
        f"Expectancy: ₹{metrics.get('expectancy', 0)}"
    )
