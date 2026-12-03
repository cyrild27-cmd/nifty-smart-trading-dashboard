import pandas as pd
import numpy as np


# =========================================
# MARKET REGIME DETECTION ENGINE
# =========================================

def prepare_market_data(df):

    if df is None or df.empty:
        raise ValueError("Market candle data is empty.")

    data = df.copy()

    required = ["time", "high", "low", "close"]

    missing = [
        col for col in required
        if col not in data.columns
    ]

    if missing:
        raise ValueError(
            f"Missing required columns: {missing}"
        )

    for col in ["high", "low", "close"]:
        data[col] = pd.to_numeric(
            data[col], errors="coerce"
        )

    data["time"] = pd.to_datetime(
        data["time"], errors="coerce"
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

    if len(data) < 60:
        raise ValueError(
            "At least 60 candles are required "
            "for market regime detection."
        )

    if (data[["high", "low", "close"]] <= 0).any().any():
        raise ValueError("Market prices must be positive.")

    if (data["high"] < data["low"]).any():
        raise ValueError("Invalid candle: high is below low.")

    return data


# =========================================
# 1. CALCULATE MARKET INDICATORS
# =========================================

def calculate_regime_indicators(df):

    data = prepare_market_data(df)

    close = data["close"]
    high = data["high"]
    low = data["low"]

    # -------------------------------------
    # EMA INDICATORS
    # -------------------------------------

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

    # EMA 50 slope over 10 candles
    data["ema50_slope"] = (
        data["ema50"] - data["ema50"].shift(10)
    ) / data["ema50"].shift(10) * 100

    # -------------------------------------
    # ATR - AVERAGE TRUE RANGE
    # -------------------------------------

    previous_close = close.shift(1)

    true_range = pd.concat(
        [
            high - low,
            (high - previous_close).abs(),
            (low - previous_close).abs()
        ],
        axis=1
    ).max(axis=1)

    data["atr14"] = true_range.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    data["atr_percent"] = (
        data["atr14"] / close
    ) * 100

    # -------------------------------------
    # ADX - TREND STRENGTH
    # -------------------------------------

    up_move = high.diff()

    down_move = -low.diff()

    plus_dm = pd.Series(
        np.where(
            (up_move > down_move) & (up_move > 0),
            up_move,
            0
        ),
        index=data.index
    )

    minus_dm = pd.Series(
        np.where(
            (down_move > up_move) & (down_move > 0),
            down_move,
            0
        ),
        index=data.index
    )

    atr_smooth = true_range.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    plus_di = (
        100 * plus_dm.ewm(
            alpha=1 / 14,
            adjust=False,
            min_periods=14
        ).mean() / atr_smooth.replace(0, np.nan)
    )

    minus_di = (
        100 * minus_dm.ewm(
            alpha=1 / 14,
            adjust=False,
            min_periods=14
        ).mean() / atr_smooth.replace(0, np.nan)
    )

    dx = (
        100 * (plus_di - minus_di).abs()
        / (plus_di + minus_di).replace(0, np.nan)
    )

    data["plus_di"] = plus_di
    data["minus_di"] = minus_di

    data["adx14"] = dx.ewm(
        alpha=1 / 14,
        adjust=False,
        min_periods=14
    ).mean()

    # -------------------------------------
    # BOLLINGER BAND WIDTH
    # -------------------------------------

    middle = close.rolling(20).mean()

    deviation = close.rolling(20).std()

    upper = middle + (2 * deviation)

    lower = middle - (2 * deviation)

    data["bb_width"] = (
        (upper - lower) / middle
    ) * 100

    # -------------------------------------
    # HISTORICAL VOLATILITY COMPARISON
    # -------------------------------------

    data["atr_median"] = data["atr_percent"].rolling(
        60,
        min_periods=30
    ).median()

    data["atr_ratio"] = (
        data["atr_percent"]
        / data["atr_median"].replace(0, np.nan)
    )

    return data


# =========================================
# 2. CLASSIFY MARKET REGIME
# =========================================

def classify_market_regime(latest):

    close = latest.get("close")
    ema20 = latest.get("ema20")
    ema50 = latest.get("ema50")
    ema200 = latest.get("ema200")
    slope = latest.get("ema50_slope")
    adx = latest.get("adx14")
    plus_di = latest.get("plus_di")
    minus_di = latest.get("minus_di")
    atr_ratio = latest.get("atr_ratio")

    values = [
        close, ema20, ema50, slope,
        adx, plus_di, minus_di
    ]

    if any(pd.isna(value) for value in values):

        return {
            "regime": "INSUFFICIENT DATA",
            "direction": "UNKNOWN",
            "trend_strength": "UNKNOWN",
            "volatility": "UNKNOWN",
            "confidence": "LOW",
            "reasons": [
                "Not enough valid indicator data."
            ]
        }

    close = float(close)
    ema20 = float(ema20)
    ema50 = float(ema50)
    slope = float(slope)
    adx = float(adx)
    plus_di = float(plus_di)
    minus_di = float(minus_di)

    atr_ratio = (
        float(atr_ratio)
        if pd.notna(atr_ratio)
        else None
    )

    reasons = []

    # -------------------------------------
    # VOLATILITY CLASSIFICATION
    # -------------------------------------

    if atr_ratio is None:

        volatility = "UNKNOWN"

    elif atr_ratio >= 1.5:

        volatility = "HIGH"

        reasons.append(
            "ATR is significantly above its recent median."
        )

    elif atr_ratio <= 0.75:

        volatility = "LOW"

        reasons.append(
            "ATR is below its recent median."
        )

    else:

        volatility = "NORMAL"

    # -------------------------------------
    # TREND STRENGTH
    # -------------------------------------

    if adx >= 25:

        trend_strength = "STRONG"

    elif adx >= 20:

        trend_strength = "DEVELOPING"

    else:

        trend_strength = "WEAK"

    # -------------------------------------
    # TREND DIRECTION
    # -------------------------------------

    bullish_alignment = (
        close > ema20 > ema50
        and plus_di > minus_di
        and slope > 0.02
    )

    bearish_alignment = (
        close < ema20 < ema50
        and minus_di > plus_di
        and slope < -0.02
    )

    if bullish_alignment:

        direction = "BULLISH"

        reasons.append(
            "Price and moving averages show bullish alignment."
        )

    elif bearish_alignment:

        direction = "BEARISH"

        reasons.append(
            "Price and moving averages show bearish alignment."
        )

    else:

        direction = "NEUTRAL"

        reasons.append(
            "Trend direction is not clearly aligned."
        )

    # -------------------------------------
    # FINAL MARKET REGIME
    # -------------------------------------

    if volatility == "HIGH":

        regime = "HIGH VOLATILITY"

        reasons.append(
            "Price movement is unusually volatile."
        )

    elif adx < 20 and direction == "NEUTRAL":

        regime = "SIDEWAYS MARKET"

        reasons.append(
            "ADX indicates weak directional momentum."
        )

    elif adx >= 25 and direction == "BULLISH":

        regime = "BULLISH TREND"

    elif adx >= 25 and direction == "BEARISH":

        regime = "BEARISH TREND"

    else:

        regime = "TRANSITIONAL MARKET"

        reasons.append(
            "Trend confirmation is incomplete."
        )

    # -------------------------------------
    # CONFIDENCE
    # -------------------------------------

    if (
        trend_strength == "STRONG"
        and direction != "NEUTRAL"
        and volatility != "HIGH"
    ):

        confidence = "HIGH"

    elif (
        trend_strength == "DEVELOPING"
        and direction != "NEUTRAL"
    ):

        confidence = "MEDIUM"

    else:

        confidence = "LOW"

    return {
        "regime": regime,
        "direction": direction,
        "trend_strength": trend_strength,
        "volatility": volatility,
        "adx": round(adx, 2),
        "atr_ratio": (
            round(atr_ratio, 2)
            if atr_ratio is not None
            else None
        ),
        "confidence": confidence,
        "reasons": reasons
    }


# =========================================
# 3. MAIN MARKET REGIME FUNCTION
# =========================================

def detect_market_regime(df):

    data = calculate_regime_indicators(df)

    latest = data.iloc[-1]

    result = classify_market_regime(latest)

    result["latest_price"] = round(
        float(latest["close"]), 2
    )

    result["latest_time"] = str(
        latest["time"]
    )

    result["indicators"] = {
        "ema20": round(float(latest["ema20"]), 2),
        "ema50": round(float(latest["ema50"]), 2),
        "ema200": (
            round(float(latest["ema200"]), 2)
            if pd.notna(latest["ema200"])
            else None
        ),
        "adx": (
            round(float(latest["adx14"]), 2)
            if pd.notna(latest["adx14"])
            else None
        ),
        "atr": (
            round(float(latest["atr14"]), 2)
            if pd.notna(latest["atr14"])
            else None
        ),
        "atr_percent": (
            round(float(latest["atr_percent"]), 3)
            if pd.notna(latest["atr_percent"])
            else None
        ),
        "plus_di": (
            round(float(latest["plus_di"]), 2)
            if pd.notna(latest["plus_di"])
            else None
        ),
        "minus_di": (
            round(float(latest["minus_di"]), 2)
            if pd.notna(latest["minus_di"])
            else None
        )
    }

    return {
        "analysis": result,
        "data": data
    }
