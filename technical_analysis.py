"""Technical indicators for validated market candles."""
import pandas as pd
import numpy as np

from timestamp_utils import to_ist_series


def calculate_indicators(df):
    if df is None or df.empty:
        return df
    df = df.copy()
    required = ["open", "high", "low", "close", "volume"]
    for col in required:
        if col not in df.columns:
            raise ValueError(f"Missing column: {col}")
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["high", "low", "close"])

    df["ema9"] = df["close"].ewm(span=9, adjust=False).mean()
    df["ema20"] = df["close"].ewm(span=20, adjust=False).mean()
    df["ema50"] = df["close"].ewm(span=50, adjust=False).mean()
    df["ema200"] = df["close"].ewm(span=200, adjust=False).mean()

    delta = df["close"].diff()
    gain, loss = delta.clip(lower=0), -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    avg_loss = loss.ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    df["rsi14"] = 100 - (100 / (1 + rs))
    df.loc[(avg_loss == 0) & (avg_gain > 0), "rsi14"] = 100
    df.loc[(avg_gain == 0) & (avg_loss > 0), "rsi14"] = 0

    ema12 = df["close"].ewm(span=12, adjust=False).mean()
    ema26 = df["close"].ewm(span=26, adjust=False).mean()
    df["macd"] = ema12 - ema26
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]

    previous_close = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - previous_close).abs(),
        (df["low"] - previous_close).abs()
    ], axis=1).max(axis=1)
    df["atr14"] = tr.ewm(alpha=1/14, adjust=False, min_periods=14).mean()

    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    volume = pd.to_numeric(df["volume"], errors="coerce")
    # Negative volume is invalid. Missing volume must not be converted to zero.
    volume = volume.where(volume >= 0)

    if "time" in df.columns:
        normalized_time = to_ist_series(df["time"], index=df.index)
        df["time"] = normalized_time
        trading_day = normalized_time.dt.date
        vwap = pd.Series(np.nan, index=df.index, dtype=float)
        for day in trading_day.dropna().unique():
            mask = trading_day == day
            day_volume = volume.loc[mask]
            # Withhold the whole session VWAP if any volume is missing/invalid.
            if day_volume.isna().any() or day_volume.sum() <= 0:
                continue
            pv = typical_price.loc[mask] * day_volume
            vwap.loc[mask] = pv.cumsum() / day_volume.cumsum().replace(0, np.nan)
        df["vwap"] = vwap
    else:
        if volume.isna().any() or volume.sum() <= 0:
            df["vwap"] = np.nan
        else:
            df["vwap"] = (typical_price * volume).cumsum() / volume.cumsum().replace(0, np.nan)

    multiplier = 3
    hl2 = (df["high"] + df["low"]) / 2
    upper_band = hl2 + multiplier * df["atr14"]
    lower_band = hl2 - multiplier * df["atr14"]
    final_upper, final_lower = upper_band.copy(), lower_band.copy()
    supertrend = pd.Series(np.nan, index=df.index, dtype=float)
    direction = pd.Series(0, index=df.index, dtype=int)

    for i in range(1, len(df)):
        if pd.isna(final_upper.iloc[i - 1]) or pd.isna(final_lower.iloc[i - 1]):
            continue
        if upper_band.iloc[i] < final_upper.iloc[i - 1] or df["close"].iloc[i - 1] > final_upper.iloc[i - 1]:
            final_upper.iloc[i] = upper_band.iloc[i]
        else:
            final_upper.iloc[i] = final_upper.iloc[i - 1]
        if lower_band.iloc[i] > final_lower.iloc[i - 1] or df["close"].iloc[i - 1] < final_lower.iloc[i - 1]:
            final_lower.iloc[i] = lower_band.iloc[i]
        else:
            final_lower.iloc[i] = final_lower.iloc[i - 1]
        if df["close"].iloc[i] > final_upper.iloc[i - 1]:
            direction.iloc[i] = 1
        elif df["close"].iloc[i] < final_lower.iloc[i - 1]:
            direction.iloc[i] = -1
        else:
            direction.iloc[i] = direction.iloc[i - 1]
        if direction.iloc[i] == 1:
            supertrend.iloc[i] = final_lower.iloc[i]
        elif direction.iloc[i] == -1:
            supertrend.iloc[i] = final_upper.iloc[i]

    df["supertrend"] = supertrend
    df["supertrend_direction"] = direction
    return df
