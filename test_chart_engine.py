import pandas as pd
from chart_engine import build_candlestick_figure, prepare_chart_data


def sample_ohlc():
    return pd.DataFrame({
        "time": pd.date_range("2026-12-07 09:15", periods=10, freq="5min", tz="Asia/Kolkata"),
        "open": [25000, 25002, 24998, 25005, 25003, 25008, 25006, 25010, 25009, 25014],
        "high": [25010, 25008, 25007, 25012, 25011, 25015, 25013, 25018, 25016, 25020],
        "low": [24995, 24996, 24990, 25000, 24999, 25002, 25001, 25005, 25003, 25008],
        "close": [25005, 24998, 25004, 25003, 25009, 25006, 25011, 25009, 25015, 25018],
        "ema9": [25000 + i for i in range(10)],
    })


def test_chart_builds_candlestick_trace_and_ema_overlay():
    fig, diagnostics = build_candlestick_figure(sample_ohlc(), "NIFTY test", max_candles=8)
    assert fig.data[0].type == "candlestick"
    assert len(fig.data) == 2
    assert diagnostics["valid_rows"] == 8
    assert diagnostics["trimmed_rows"] == 2
    assert diagnostics["invalid_rows"] == 0
    assert diagnostics["nonzero_bodies"] == 8


def test_invalid_ohlc_row_is_excluded_and_counted():
    df = sample_ohlc()
    df.loc[0, "high"] = 1
    chart_df, diagnostics = prepare_chart_data(df, max_candles=20)
    assert len(chart_df) == 9
    assert diagnostics["invalid_rows"] == 1


def test_doji_candles_are_reported_without_changing_prices():
    df = sample_ohlc()
    df["close"] = df["open"]
    chart_df, diagnostics = prepare_chart_data(df, max_candles=20)
    assert diagnostics["nonzero_bodies"] == 0
    assert (chart_df["open"] == chart_df["close"]).all()


def test_signal_labels_are_anchored_to_exact_candles_and_staggered():
    from chart_engine import add_candle_signal_labels
    import plotly.graph_objects as go

    fig = go.Figure()
    events = [
        {"x": 4, "y": 24990, "label": "BUY PE", "side": "bottom"},
        {"x": 5, "y": 25020, "label": "BUY CE", "side": "top"},
        {"x": 6, "y": 24985, "label": "FAILED DOWN", "side": "bottom"},
    ]
    add_candle_signal_labels(fig, events)

    assert len(fig.layout.annotations) == 3
    assert [item.x for item in fig.layout.annotations] == [4, 5, 6]
    assert [item.y for item in fig.layout.annotations] == [24990, 25020, 24985]
    assert len({item.ay for item in fig.layout.annotations}) == 3
    assert all(item.showarrow for item in fig.layout.annotations)


def test_signal_label_limit_keeps_latest_events_only():
    from chart_engine import add_candle_signal_labels
    import plotly.graph_objects as go

    fig = go.Figure()
    events = [
        {"x": i, "y": 25000 + i, "label": "BUY", "side": "bottom"}
        for i in range(9)
    ]
    add_candle_signal_labels(fig, events, max_labels=4)

    assert [item.x for item in fig.layout.annotations] == [5, 6, 7, 8]
