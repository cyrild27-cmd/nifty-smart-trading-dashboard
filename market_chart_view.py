"""Multi-panel Plotly chart workspace for verified Upstox candles."""
from __future__ import annotations
import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def build_market_chart(frame: pd.DataFrame, title: str, *,
                       overlays=("EMA 9", "EMA 20", "EMA 50", "VWAP", "SuperTrend"),
                       show_signals=True, max_candles: int = 80):
    if frame is None or frame.empty:
        raise ValueError("No candle data to chart.")
    df = frame.copy().sort_values("time").reset_index(drop=True)
    # Keep the chart readable on mobile; metrics still use the full fetched frame.
    max_candles = max(20, min(int(max_candles), 300))
    df = df.tail(max_candles).reset_index(drop=True)
    has_volume = "volume" in df and pd.to_numeric(df["volume"], errors="coerce").fillna(0).sum() > 0
    rows = 4 if has_volume else 3
    heights = [0.58, 0.14, 0.14, 0.14] if has_volume else [0.64, 0.18, 0.18]
    specs = [[{"secondary_y": False}]] + [[{"secondary_y": False}]] * (rows - 1)
    names = ["Price", "Volume", "RSI", "MACD"] if has_volume else ["Price", "RSI", "MACD"]
    fig = make_subplots(rows=rows, cols=1, shared_xaxes=True, vertical_spacing=0.025,
                        row_heights=heights, subplot_titles=names)
    x = df["time"]
    fig.add_trace(go.Candlestick(
        x=x, open=df["open"], high=df["high"], low=df["low"], close=df["close"],
        name="OHLC", increasing_line_color="#089981", decreasing_line_color="#F23645",
        increasing_fillcolor="#089981", decreasing_fillcolor="#F23645",
        customdata=np.column_stack([df.get("volume", pd.Series([np.nan]*len(df))),
                                    df.get("oi", pd.Series([np.nan]*len(df)))]),
        hovertemplate=("Time: %{x|%d %b %Y %H:%M}<br>O: %{open:.2f}<br>"
                       "H: %{high:.2f}<br>L: %{low:.2f}<br>C: %{close:.2f}"
                       "<br>Volume: %{customdata[0]}<br>OI: %{customdata[1]}<extra></extra>"),
    ), row=1, col=1)
    overlay_map = {
        "EMA 9": ("ema9", "#2962FF"), "EMA 20": ("ema20", "#FF9800"),
        "EMA 50": ("ema50", "#AB47BC"), "EMA 200": ("ema200", "#26A69A"),
        "VWAP": ("vwap", "#E040FB"), "SuperTrend": ("supertrend", "#00A884"),
        "Bollinger Bands": ("bb_upper", "#90A4AE"),
    }
    for label, (column, color) in overlay_map.items():
        if label in overlays and column in df and df[column].notna().any():
            fig.add_trace(go.Scatter(x=x, y=df[column], mode="lines", name=label,
                                     line={"width": 1.25, "color": color, "dash": "dot" if label == "Bollinger Bands" else "solid"},
                                     connectgaps=False), row=1, col=1)
            if label == "Bollinger Bands" and "bb_lower" in df:
                fig.add_trace(go.Scatter(x=x, y=df["bb_lower"], mode="lines",
                    name="Bollinger lower", line={"width":1.0,"color":color,"dash":"dot"},
                    connectgaps=False, showlegend=False), row=1, col=1)
    if show_signals and {"ema9", "ema20", "supertrend_direction"}.issubset(df.columns):
        fast, slow, direction = df["ema9"], df["ema20"], df["supertrend_direction"]
        up = (fast.shift(1) <= slow.shift(1)) & (fast > slow) & (direction == 1)
        down = (fast.shift(1) >= slow.shift(1)) & (fast < slow) & (direction == -1)
        # Exclude the last candle: it may still be forming.
        if len(df) > 1:
            up.iloc[-1] = False
            down.iloc[-1] = False
        buy = df[up.fillna(False)].copy()
        sell = df[down.fillna(False)].copy()
        # Compact B/S tags reduce visual obstruction; hover text retains full meaning.
        atr = pd.to_numeric(df.get("atr14", pd.Series(index=df.index, dtype=float)), errors="coerce")
        pad = atr.fillna((df["high"] - df["low"]).rolling(10, min_periods=1).mean()).fillna(0) * 0.12
        if not buy.empty:
            buy = buy.tail(6)
            buy_y = buy["low"] - pad.loc[buy.index]
            fig.add_trace(go.Scatter(x=buy["time"], y=buy_y, mode="markers+text",
                text=["B"] * len(buy), textposition="bottom center",
                textfont={"size":8,"color":"#089981"}, cliponaxis=True,
                name="Technical BUY (B)", marker={"symbol":"triangle-up","size":7,"color":"#089981"},
                hovertemplate="CONFIRMED technical BUY · closed candle<br>%{x}<br>Marker %{y:.2f}<extra></extra>"),
                row=1,col=1)
        if not sell.empty:
            sell = sell.tail(6)
            sell_y = sell["high"] + pad.loc[sell.index]
            fig.add_trace(go.Scatter(x=sell["time"], y=sell_y, mode="markers+text",
                text=["S"] * len(sell), textposition="top center",
                textfont={"size":8,"color":"#F23645"}, cliponaxis=True,
                name="Technical SELL (S)", marker={"symbol":"triangle-down","size":7,"color":"#F23645"},
                hovertemplate="CONFIRMED technical SELL · closed candle<br>%{x}<br>Marker %{y:.2f}<extra></extra>"),
                row=1,col=1)
    rsi_row = 3 if has_volume else 2
    macd_row = 4 if has_volume else 3
    if has_volume:
        colors = np.where(df["close"] >= df["open"], "#089981", "#F23645")
        fig.add_trace(go.Bar(x=x, y=df["volume"], marker_color=colors, name="Volume",
                             hovertemplate="%{x}<br>Volume %{y:,.0f}<extra></extra>"),
                      row=2,col=1)
    if "rsi14" in df:
        fig.add_trace(go.Scatter(x=x,y=df["rsi14"],name="RSI 14",
                                 line={"color":"#7E57C2","width":1.4}),row=rsi_row,col=1)
        fig.add_hline(y=70,line_dash="dot",line_color="#F23645",row=rsi_row,col=1)
        fig.add_hline(y=30,line_dash="dot",line_color="#089981",row=rsi_row,col=1)
    if "macd" in df and "macd_signal" in df:
        fig.add_trace(go.Bar(x=x,y=df["macd_hist"],name="MACD histogram",
                             marker_color=np.where(df["macd_hist"]>=0,"#089981","#F23645")),
                      row=macd_row,col=1)
        fig.add_trace(go.Scatter(x=x,y=df["macd"],name="MACD",
                                 line={"color":"#2962FF","width":1.2}),row=macd_row,col=1)
        fig.add_trace(go.Scatter(x=x,y=df["macd_signal"],name="Signal",
                                 line={"color":"#FF9800","width":1.2}),row=macd_row,col=1)
    fig.update_layout(
        title={"text":title,"x":0.01,"xanchor":"left"},
        template="plotly_dark", height=680, autosize=True,
        margin={"l":18,"r":18,"t":82,"b":24},
        hovermode="x unified", dragmode="pan",
        xaxis_rangeslider_visible=False,
        legend={"orientation":"h","y":1.12,"x":0,"xanchor":"left","font":{"size":10},"tracegroupgap":4},
        uirevision="market-chart",
    )
    price_min = float(df["low"].min())
    price_max = float(df["high"].max())
    price_span = max(price_max - price_min, abs(price_max) * 0.001, 0.01)
    fig.update_yaxes(title_text="Price",row=1,col=1, fixedrange=False,
                     range=[price_min - price_span * 0.045, price_max + price_span * 0.045])
    if has_volume: fig.update_yaxes(title_text="Volume",row=2,col=1)
    fig.update_yaxes(title_text="RSI",range=[0,100],row=rsi_row,col=1)
    fig.update_yaxes(title_text="MACD",row=macd_row,col=1)
    fig.update_xaxes(showspikes=True,spikemode="across",spikesnap="cursor")
    fig.update_yaxes(showspikes=True,spikemode="across",spikesnap="cursor")
    return fig
