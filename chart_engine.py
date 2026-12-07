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
    tick_count = min(8, len(chart_df))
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

    fig.update_layout(
        title={"text": title, "x": 0.02, "xanchor": "left"},
        height=560,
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
