"""Candlestick chart preparation and rendering helpers for the dashboard."""

import numpy as np
import pandas as pd
import plotly.graph_objects as go

OHLC_COLUMNS = ["open", "high", "low", "close"]
INDICATOR_COLUMNS = ["ema9", "ema20", "ema50", "ema200"]


def prepare_chart_data(df, max_candles=80):
    """Validate OHLC rows and return a compact, chronological chart dataset.

    Original OHLC prices are never changed. Invalid rows are excluded and
    diagnostic statistics help distinguish tiny real bodies from rendering issues.
    """
    empty_diagnostics = {
        "input_rows": 0,
        "valid_rows": 0,
        "invalid_rows": 0,
        "trimmed_rows": 0,
        "nonzero_bodies": 0,
        "body_percent": 0.0,
        "median_body": None,
        "median_range": None,
        "median_body_percent_of_range": None,
    }
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return pd.DataFrame(), empty_diagnostics.copy()

    work = df.copy()
    if "time" not in work.columns:
        if work.index.name == "time":
            work = work.reset_index()
        else:
            raise ValueError("Chart data is missing the time column.")

    missing = [column for column in OHLC_COLUMNS if column not in work.columns]
    if missing:
        raise ValueError("Chart data is missing OHLC columns: " + ", ".join(missing))

    input_rows = len(work)
    work["time"] = pd.to_datetime(work["time"], errors="coerce")
    for column in OHLC_COLUMNS + [c for c in INDICATOR_COLUMNS if c in work.columns]:
        work[column] = pd.to_numeric(work[column], errors="coerce")

    finite = work["time"].notna()
    for column in OHLC_COLUMNS:
        finite &= work[column].notna() & np.isfinite(work[column])

    tolerance = 1e-8
    integrity = (
        (work["high"] + tolerance >= work[["open", "close"]].max(axis=1))
        & (work["low"] - tolerance <= work[["open", "close"]].min(axis=1))
        & (work["high"] >= work["low"])
    )
    valid_all = work.loc[finite & integrity].copy()
    valid_all = valid_all.drop_duplicates(subset=["time"], keep="last")
    valid_all = valid_all.sort_values("time")
    valid_before_limit = len(valid_all)
    invalid_rows = max(0, input_rows - valid_before_limit)
    valid = valid_all.tail(max(1, int(max_candles))).reset_index(drop=True)

    body_sizes = (valid["close"] - valid["open"]).abs()
    candle_ranges = (valid["high"] - valid["low"]).clip(lower=0)
    body_pct = (100 * body_sizes.div(candle_ranges.replace(0, np.nan))).replace(
        [np.inf, -np.inf], np.nan
    )
    nonzero_bodies = int((body_sizes > tolerance).sum())
    valid_rows = len(valid)
    diagnostics = {
        "input_rows": input_rows,
        "valid_rows": valid_rows,
        "invalid_rows": invalid_rows,
        "trimmed_rows": max(0, valid_before_limit - valid_rows),
        "nonzero_bodies": nonzero_bodies,
        "body_percent": round((100 * nonzero_bodies / valid_rows), 1) if valid_rows else 0.0,
        "median_body": round(float(body_sizes.median()), 4) if valid_rows else None,
        "median_range": round(float(candle_ranges.median()), 4) if valid_rows else None,
        "median_body_percent_of_range": round(float(body_pct.median()), 1)
        if body_pct.notna().any() else None,
    }
    return valid, diagnostics


def add_candle_signal_labels(fig, events, max_labels=3):
    """Show a small, staggered set of labels anchored to their signal candles."""
    if fig is None or not events:
        return fig

    # Suppress only repetitive same-side/same-label clusters. Distinct
    # events (for example BUY PE, BUY CE, FAILED DOWN) must remain visible
    # at their exact candle coordinates even when adjacent.
    selected = []
    min_gap = 3
    recent_events = list(events)[-max(1, int(max_labels)):]
    for event in reversed(recent_events):
        repetitive_nearby = any(
            str(event.get("label", "")) == str(item.get("label", ""))
            and str(event.get("side", "")) == str(item.get("side", ""))
            and abs(int(event["x"]) - int(item["x"])) < min_gap
            for item in selected
        )
        if not repetitive_nearby:
            selected.append(event)
        if len(selected) >= max(1, int(max_labels)):
            break
    selected.reverse()

    x_values = [int(event["x"]) for event in selected]
    y_values = [float(event["y"]) for event in selected]
    labels = [str(event["label"]) for event in selected]
    # Alternate label sides to prevent neighbouring labels from colliding.
    positions = [
        "top center" if i % 2 == 0 else "bottom center"
        for i, _ in enumerate(selected)
    ]
    colors = [
        "#008F5A" if event.get("side") == "top" else "#C62828"
        for event in selected
    ]
    hover = [str(event.get("hover", event["label"])) for event in selected]

    fig.add_trace(go.Scatter(
        x=x_values,
        y=y_values,
        mode="markers+text",
        name="Early / candle signals",
        text=labels,
        textposition=positions,
        textfont={"size": 9, "color": colors},
        hovertext=hover,
        hovertemplate="%{hovertext}<extra></extra>",
        marker={
            "symbol": "circle",
            "size": 7,
            "color": colors,
            "line": {"color": "white", "width": 1},
        },
        cliponaxis=False,
    ))
    return fig

def build_candlestick_figure(df, title, max_candles=80):
    """Build a candlestick chart with evenly spaced bars and optional EMA overlays.

    The horizontal plotting coordinate is an ordinal index, not elapsed clock
    time. This prevents overnight/weekend gaps from compressing candle bodies.
    Actual IST timestamps are retained in tick labels and hover information.
    """
    chart_df, diagnostics = prepare_chart_data(df, max_candles=max_candles)
    if chart_df.empty:
        raise ValueError("No valid OHLC candles are available to draw.")

    x_values = list(range(len(chart_df)))
    time_labels = chart_df["time"].dt.strftime("%d %b %Y %H:%M").tolist()
    tick_count = min(6, len(chart_df))
    tick_positions = sorted(set(
        int(round(i * (len(chart_df) - 1) / max(1, tick_count - 1)))
        for i in range(tick_count)
    ))
    tick_labels = [time_labels[i] for i in tick_positions]

    fig = go.Figure()
    fig.add_trace(
        go.Candlestick(
            x=x_values,
            open=chart_df["open"],
            high=chart_df["high"],
            low=chart_df["low"],
            close=chart_df["close"],
            customdata=time_labels,
            name="Price",
            increasing={
                "line": {"color": "#008F5A", "width": 1.5},
                "fillcolor": "#00B878",
            },
            decreasing={
                "line": {"color": "#C62828", "width": 1.5},
                "fillcolor": "#EF5350",
            },
            whiskerwidth=0.8,
            hovertemplate=(
                "Time: %{customdata}<br>"
                "Open: %{open:.2f}<br>High: %{high:.2f}<br>"
                "Low: %{low:.2f}<br>Close: %{close:.2f}<extra></extra>"
            ),
        )
    )

    for column, label in [
        ("ema9", "EMA 9"),
        ("ema20", "EMA 20"),
        ("ema50", "EMA 50"),
        ("ema200", "EMA 200"),
    ]:
        if column in chart_df.columns and chart_df[column].notna().any():
            fig.add_trace(
                go.Scatter(
                    x=x_values,
                    y=chart_df[column],
                    mode="lines",
                    name=label,
                    line={"width": 1.5},
                    connectgaps=False,
                )
            )

    # Technical triggers are separate from seven-engine trade approval.
    # Exclude the final candle because it may still be forming.
    if {"ema9", "ema20", "supertrend_direction"}.issubset(chart_df.columns):
        ema9 = pd.to_numeric(chart_df["ema9"], errors="coerce")
        ema20 = pd.to_numeric(chart_df["ema20"], errors="coerce")
        trend = pd.to_numeric(chart_df["supertrend_direction"], errors="coerce")

        buy_x, buy_y, buy_text = [], [], []
        sell_x, sell_y, sell_text = [], [], []
        technical_events = []

        for i in range(1, max(1, len(chart_df) - 1)):
            values = [
                ema9.iloc[i - 1], ema20.iloc[i - 1],
                ema9.iloc[i], ema20.iloc[i], trend.iloc[i]
            ]
            if not all(pd.notna(v) and np.isfinite(v) for v in values):
                continue

            crossed_up = (
                ema9.iloc[i - 1] <= ema20.iloc[i - 1]
                and ema9.iloc[i] > ema20.iloc[i]
            )
            crossed_down = (
                ema9.iloc[i - 1] >= ema20.iloc[i - 1]
                and ema9.iloc[i] < ema20.iloc[i]
            )

            if crossed_up and trend.iloc[i] == 1:
                buy_x.append(x_values[i])
                buy_y.append(chart_df["low"].iloc[i])
                buy_text.append(
                    f"Technical BUY trigger | {time_labels[i]} | "
                    f"Close {chart_df['close'].iloc[i]:.2f}"
                )
                technical_events.append({
                    "x": x_values[i], "y": chart_df["low"].iloc[i],
                    "label": "BUY", "side": "bottom",
                    "hover": buy_text[-1],
                })

            elif crossed_down and trend.iloc[i] == -1:
                sell_x.append(x_values[i])
                sell_y.append(chart_df["high"].iloc[i])
                sell_text.append(
                    f"Technical SELL trigger | {time_labels[i]} | "
                    f"Close {chart_df['close'].iloc[i]:.2f}"
                )
                technical_events.append({
                    "x": x_values[i], "y": chart_df["high"].iloc[i],
                    "label": "SELL", "side": "top",
                    "hover": sell_text[-1],
                })

        if buy_x:
            fig.add_trace(go.Scatter(
                x=buy_x, y=buy_y, mode="markers",
                name="Technical BUY trigger",
                text=buy_text,
                hovertemplate="%{text}<extra></extra>",
                marker={"symbol": "triangle-up", "size": 13, "color": "#008F5A"},
            ))

        if sell_x:
            fig.add_trace(go.Scatter(
                x=sell_x, y=sell_y, mode="markers",
                name="Technical SELL trigger",
                text=sell_text,
                hovertemplate="%{text}<extra></extra>",
                marker={"symbol": "triangle-down", "size": 13, "color": "#C62828"},
            ))

    fig.update_layout(
        title={"text": title, "x": 0.02, "xanchor": "left"},
        height=640,
        autosize=True,
        template="plotly_white",
        margin={"l": 8, "r": 8, "t": 48, "b": 8},
        xaxis={
            "title": "Time (IST)",
            "type": "linear",
            "tickmode": "array",
            "tickvals": tick_positions,
            "ticktext": tick_labels,
            "range": [-0.5, max(0.5, len(chart_df) - 0.5)],
            "showgrid": True,
            "automargin": True,
            "zeroline": False,
        },
        yaxis={"title": "Index level", "fixedrange": False, "automargin": True},
        legend={"orientation": "h", "y": 1.02, "x": 0},
        hovermode="x unified",
        dragmode="pan",
    )
    fig.update_xaxes(showspikes=True, spikemode="across", spikesnap="cursor")
    fig.update_yaxes(showspikes=True, spikemode="across", spikesnap="cursor")
    return fig, diagnostics
