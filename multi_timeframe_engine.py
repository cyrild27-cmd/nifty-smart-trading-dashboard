import pandas as pd
import numpy as np


# ==========================================================
# MULTI-TIMEFRAME ANALYSIS ENGINE
# Supports 5-minute, 15-minute, 30-minute and Daily analysis
# ==========================================================


def prepare_dataframe(df):

    if df is None or df.empty:
        raise ValueError("No candle data available.")

    data = df.copy()

    required = ["time", "open", "high", "low", "close"]

    for col in required:
        if col not in data.columns:
            raise ValueError(f"Missing required column: {col}")

    data["time"] = pd.to_datetime(data["time"])

    numeric_columns = ["open", "high", "low", "close"]

    for col in numeric_columns:
        data[col] = pd.to_numeric(
            data[col],
            errors="coerce"
        )

    if "volume" not in data.columns:
        data["volume"] = 0

    if "oi" not in data.columns:
        data["oi"] = 0

    data["volume"] = pd.to_numeric(
        data["volume"],
        errors="coerce"
    ).fillna(0)

    data["oi"] = pd.to_numeric(
        data["oi"],
        errors="coerce"
    ).fillna(0)

    data = data.dropna(
        subset=["time", "open", "high", "low", "close"]
    )

    data = data.sort_values("time")

    data = data.drop_duplicates(
        subset=["time"],
        keep="last"
    )

    return data.reset_index(drop=True)


# ==========================================================
# RESAMPLE CANDLES
# ==========================================================

def resample_candles(df, timeframe):

    data = prepare_dataframe(df)

    data = data.set_index("time")

    if timeframe == "5m":
        return data.reset_index()

    timeframe_map = {
        "15m": "15min",
        "30m": "30min",
        "Daily": "1D"
    }

    if timeframe not in timeframe_map:
        raise ValueError("Unsupported timeframe.")

    rule = timeframe_map[timeframe]

    if timeframe == "Daily":

        result = data.resample(
            rule,
            origin="start_day",
            offset="9h15min"
        ).agg({
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
            "oi": "last"
        })

    else:

        result = data.resample(
            rule,
            origin="start_day",
            offset="9h15min"
        ).agg({
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
            "oi": "last"
        })

    result = result.dropna(
        subset=["open", "high", "low", "close"]
    )

    result = result.reset_index()

    return result


# ==========================================================
# CALCULATE INDICATORS
# ==========================================================

def calculate_timeframe_indicators(df):

    data = df.copy()

    close = data["close"]

    data["ema9"] = close.ewm(
        span=9,
        adjust=False
    ).mean()

    data["ema20"] = close.ewm(
        span=20,
        adjust=False
    ).mean()

    data["ema50"] = close.ewm(
        span=50,
        adjust=False
    ).mean()

    data["ema200"] = close.ewm(
        span=200,
        adjust=False
    ).mean()

    # RSI 14

    delta = close.diff()

    gain = delta.clip(lower=0)

    loss = -delta.clip(upper=0)

    avg_gain = gain.ewm(
        alpha=1 / 14,
        adjust=False
    ).mean()

    avg_loss = loss.ewm(
        alpha=1 / 14,
        adjust=False
    ).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)

    data["rsi"] = 100 - (100 / (1 + rs))

    data["rsi"] = data["rsi"].fillna(50)

    # MACD

    ema12 = close.ewm(
        span=12,
        adjust=False
    ).mean()

    ema26 = close.ewm(
        span=26,
        adjust=False
    ).mean()

    data["macd"] = ema12 - ema26

    data["macd_signal"] = data["macd"].ewm(
        span=9,
        adjust=False
    ).mean()

    return data


# ==========================================================
# ANALYSE INDIVIDUAL TIMEFRAME
# ==========================================================

def analyse_timeframe(df, timeframe):

    if df is None or len(df) < 20:

        return {
            "timeframe": timeframe,
            "signal": "INSUFFICIENT DATA",
            "score": 0,
            "close": None,
            "rsi": None,
            "reasons": ["Not enough candles available."]
        }

    data = calculate_timeframe_indicators(df)

    latest = data.iloc[-1]

    close = float(latest["close"])

    ema9 = float(latest["ema9"])

    ema20 = float(latest["ema20"])

    ema50 = float(latest["ema50"])

    rsi = float(latest["rsi"])

    macd = float(latest["macd"])

    macd_signal = float(latest["macd_signal"])

    bullish_score = 0

    bearish_score = 0

    reasons = []

    # EMA structure

    if ema9 > ema20 > ema50:

        bullish_score += 1

        reasons.append("Bullish EMA alignment")

    elif ema9 < ema20 < ema50:

        bearish_score += 1

        reasons.append("Bearish EMA alignment")

    # Price position

    if close > ema20:

        bullish_score += 1

        reasons.append("Price above EMA20")

    elif close < ema20:

        bearish_score += 1

        reasons.append("Price below EMA20")

    # RSI

    if rsi > 55:

        bullish_score += 1

        reasons.append("Positive RSI momentum")

    elif rsi < 45:

        bearish_score += 1

        reasons.append("Negative RSI momentum")

    # MACD

    if macd > macd_signal:

        bullish_score += 1

        reasons.append("Bullish MACD")

    elif macd < macd_signal:

        bearish_score += 1

        reasons.append("Bearish MACD")

    # Final classification

    if bullish_score >= 3 and bullish_score > bearish_score:

        signal = "BULLISH"

    elif bearish_score >= 3 and bearish_score > bullish_score:

        signal = "BEARISH"

    else:

        signal = "SIDEWAYS / MIXED"

    return {
        "timeframe": timeframe,
        "signal": signal,
        "bullish_score": bullish_score,
        "bearish_score": bearish_score,
        "score": bullish_score - bearish_score,
        "close": close,
        "ema9": ema9,
        "ema20": ema20,
        "ema50": ema50,
        "rsi": rsi,
        "macd": macd,
        "macd_signal": macd_signal,
        "reasons": reasons,
        "candles": len(data)
    }


# ==========================================================
# COMBINE MULTIPLE TIMEFRAMES
# ==========================================================

def combine_timeframes(results):

    bullish = 0

    bearish = 0

    sideways = 0

    valid = 0

    for timeframe, result in results.items():

        signal = result.get("signal")

        if signal == "INSUFFICIENT DATA":
            continue

        valid += 1

        if signal == "BULLISH":
            bullish += 1

        elif signal == "BEARISH":
            bearish += 1

        else:
            sideways += 1

    if valid == 0:

        overall = "INSUFFICIENT DATA"

    elif bullish >= 3 and bearish == 0:

        overall = "STRONG BULLISH ALIGNMENT"

    elif bearish >= 3 and bullish == 0:

        overall = "STRONG BEARISH ALIGNMENT"

    elif bullish > bearish:

        overall = "BULLISH BIAS"

    elif bearish > bullish:

        overall = "BEARISH BIAS"

    else:

        overall = "MIXED MARKET"

    return {
        "overall_signal": overall,
        "bullish_timeframes": bullish,
        "bearish_timeframes": bearish,
        "sideways_timeframes": sideways,
        "valid_timeframes": valid
    }


# ==========================================================
# MAIN MULTI-TIMEFRAME ENGINE
# ==========================================================

def analyse_multi_timeframe(df):

    data = prepare_dataframe(df)

    timeframes = {
        "5m": data,
        "15m": resample_candles(data, "15m"),
        "30m": resample_candles(data, "30m"),
        "Daily": resample_candles(data, "Daily")
    }

    results = {}

    for timeframe, candles in timeframes.items():

        results[timeframe] = analyse_timeframe(
            candles,
            timeframe
        )

    combined = combine_timeframes(results)

    return {
        "timeframes": results,
        "combined": combined
    }
