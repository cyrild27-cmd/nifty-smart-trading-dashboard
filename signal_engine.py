import pandas as pd


# -----------------------------------------
# SIGNAL ENGINE
# -----------------------------------------

def safe_float(value):
    try:
        number = float(value)
        if pd.isna(number):
            return None
        return number
    except (TypeError, ValueError):
        return None


def get_latest_technical_data(df):
    if df is None or df.empty:
        return None

    return df.iloc[-1]



def evaluate_technical(df):
    """
    Evaluates technical indicators.

    Technical availability requires at least two independent
    evidence groups: trend, momentum, and price confirmation.
    """

    result = {
        "score": 0,
        "available": False,
        "reasons": [],
        "warnings": [],
        "evidence_groups": []
    }

    latest = get_latest_technical_data(df)

    if latest is None:
        result["warnings"].append(
            "Technical candle data unavailable."
        )
        return result

    close = safe_float(latest.get("close"))
    ema9 = safe_float(latest.get("ema9"))
    ema20 = safe_float(latest.get("ema20"))
    ema50 = safe_float(latest.get("ema50"))
    ema200 = safe_float(latest.get("ema200"))
    rsi = safe_float(latest.get("rsi14"))
    macd = safe_float(latest.get("macd"))
    macd_signal = safe_float(latest.get("macd_signal"))
    vwap = safe_float(latest.get("vwap"))
    supertrend = safe_float(latest.get("supertrend"))

    score = 0
    trend_available = False
    momentum_available = False
    confirmation_available = False

    # EMA structure: trend evidence
    if all(x is not None for x in [close, ema9, ema20, ema50]):
        trend_available = True

        if close > ema9 > ema20 > ema50:
            score += 2
            result["reasons"].append("Bullish EMA alignment.")

        elif close < ema9 < ema20 < ema50:
            score -= 2
            result["reasons"].append("Bearish EMA alignment.")

        else:
            result["reasons"].append("EMA alignment is mixed.")

    # Long-term trend
    if close is not None and ema200 is not None:
        trend_available = True

        if close > ema200:
            score += 1
            result["reasons"].append("Price is above EMA 200.")
        else:
            score -= 1
            result["reasons"].append("Price is below EMA 200.")

    # RSI: momentum evidence
    if rsi is not None and 0 <= rsi <= 100:
        momentum_available = True

        if 50 < rsi < 70:
            score += 1
            result["reasons"].append("RSI supports bullish momentum.")

        elif 30 < rsi < 50:
            score -= 1
            result["reasons"].append("RSI indicates weak momentum.")

        elif rsi >= 70:
            result["warnings"].append("RSI is overbought.")

        elif rsi <= 30:
            result["warnings"].append("RSI is oversold.")

    # MACD: momentum evidence
    if macd is not None and macd_signal is not None:
        momentum_available = True

        if macd > macd_signal:
            score += 1
            result["reasons"].append("MACD is above its signal line.")
        else:
            score -= 1
            result["reasons"].append("MACD is below its signal line.")

    # VWAP: price confirmation
    if close is not None and vwap is not None:
        confirmation_available = True

        if close > vwap:
            score += 1
            result["reasons"].append("Price is above VWAP.")
        else:
            score -= 1
            result["reasons"].append("Price is below VWAP.")

    # Supertrend: price confirmation
    if close is not None and supertrend is not None:
        confirmation_available = True

        if close > supertrend:
            score += 1
            result["reasons"].append("Supertrend is bullish.")
        else:
            score -= 1
            result["reasons"].append("Supertrend is bearish.")

    if trend_available:
        result["evidence_groups"].append("trend")

    if momentum_available:
        result["evidence_groups"].append("momentum")

    if confirmation_available:
        result["evidence_groups"].append("price_confirmation")

    # Require at least two independent evidence groups.
    if len(result["evidence_groups"]) < 2:
        result["warnings"].append(
            "Insufficient technical evidence. "
            "At least two independent evidence groups are required."
        )
        return result

    result["available"] = True
    result["score"] = score

    return result


    result["available"] = True

    close = safe_float(latest.get("close"))
    ema9 = safe_float(latest.get("ema9"))
    ema20 = safe_float(latest.get("ema20"))
    ema50 = safe_float(latest.get("ema50"))
    ema200 = safe_float(latest.get("ema200"))
    rsi = safe_float(latest.get("rsi14"))
    macd = safe_float(latest.get("macd"))
    macd_signal = safe_float(latest.get("macd_signal"))
    vwap = safe_float(latest.get("vwap"))
    supertrend = safe_float(latest.get("supertrend"))

    score = 0

    # EMA structure
    if all(x is not None for x in [close, ema9, ema20, ema50]):

        if close > ema9 > ema20 > ema50:
            score += 2
            result["reasons"].append(
                "Bullish EMA alignment."
            )

        elif close < ema9 < ema20 < ema50:
            score -= 2
            result["reasons"].append(
                "Bearish EMA alignment."
            )

        else:
            result["reasons"].append(
                "EMA alignment is mixed."
            )

    # Long-term trend
    if close is not None and ema200 is not None:

        if close > ema200:
            score += 1
            result["reasons"].append(
                "Price is above EMA 200."
            )

        else:
            score -= 1
            result["reasons"].append(
                "Price is below EMA 200."
            )

    # RSI
    if rsi is not None:

        if 50 < rsi < 70:
            score += 1
            result["reasons"].append(
                "RSI supports bullish momentum."
            )

        elif 30 < rsi < 50:
            score -= 1
            result["reasons"].append(
                "RSI indicates weak momentum."
            )

        elif rsi >= 70:
            result["warnings"].append(
                "RSI is overbought."
            )

        elif rsi <= 30:
            result["warnings"].append(
                "RSI is oversold."
            )

    # MACD
    if macd is not None and macd_signal is not None:

        if macd > macd_signal:
            score += 1
            result["reasons"].append(
                "MACD is above its signal line."
            )

        else:
            score -= 1
            result["reasons"].append(
                "MACD is below its signal line."
            )

    # VWAP
    if close is not None and vwap is not None:

        if close > vwap:
            score += 1
            result["reasons"].append(
                "Price is above VWAP."
            )

        else:
            score -= 1
            result["reasons"].append(
                "Price is below VWAP."
            )

    # Supertrend
    if close is not None and supertrend is not None:

        if close > supertrend:
            score += 1
            result["reasons"].append(
                "Supertrend is bullish."
            )

        else:
            score -= 1
            result["reasons"].append(
                "Supertrend is bearish."
            )

    result["score"] = score

    return result


# -----------------------------------------
# FUTURES ANALYSIS
# -----------------------------------------

def evaluate_futures(futures_result):
    result = {"score": 0, "available": False, "reasons": [], "warnings": []}
    if not futures_result or not isinstance(futures_result, dict):
        result["warnings"].append("Futures data unavailable.")
        return result

    # The futures engine currently returns its analysis dictionary directly.
    # Also accept wrapped forms for compatibility with older app versions.
    data = futures_result.get("analysis", futures_result.get("intelligence", futures_result))
    if not isinstance(data, dict):
        result["warnings"].append("Invalid futures analysis format.")
        return result

    signal = str(data.get("market_signal") or data.get("signal") or "").upper().strip()
    if not signal:
        price_change = safe_float(data.get("price_change"))
        oi_change = safe_float(data.get("oi_change"))
        if price_change is not None and oi_change is not None:
            if oi_change > 0 and price_change > 0: signal = "LONG BUILD-UP"
            elif oi_change > 0 and price_change < 0: signal = "SHORT BUILD-UP"
            elif oi_change < 0 and price_change > 0: signal = "SHORT COVERING"
            elif oi_change < 0 and price_change < 0: signal = "LONG UNWINDING"
            else: signal = "NEUTRAL"

    score_map = {"LONG BUILD-UP": 2, "SHORT COVERING": 1,
                 "SHORT BUILD-UP": -2, "LONG UNWINDING": -1}
    if signal in score_map:
        result["score"] = score_map[signal]
        result["available"] = True
        result["reasons"].append("Futures signal: " + signal)
    elif signal == "NEUTRAL":
        result["available"] = True
        result["reasons"].append("Futures positioning is neutral.")
    else:
        result["warnings"].append("Futures positioning signal unavailable; check futures data and OI.")
    return result


# -----------------------------------------
# OPTIONS ANALYSIS
# -----------------------------------------

def evaluate_options(options_result):
    result = {"score": 0, "available": False, "reasons": [], "warnings": []}
    if not options_result or not isinstance(options_result, dict):
        result["warnings"].append("Options data unavailable.")
        return result

    intelligence = options_result.get("intelligence", {})
    if not isinstance(intelligence, dict):
        intelligence = {}
    pcr = safe_float(intelligence.get("aggregate_pcr", options_result.get("aggregate_pcr")))

        # Support the option-chain dataframe format stored by app_rebuilt.py.
    chain = options_result.get("data", options_result.get("option_chain"))
    if pcr is None and isinstance(chain, pd.DataFrame) and not chain.empty:
        ce_col = next((c for c in ["CE OI", "CE_OI"] if c in chain.columns), None)
        pe_col = next((c for c in ["PE OI", "PE_OI"] if c in chain.columns), None)

        if not ce_col or not pe_col:
            result["warnings"].append(
                "Both call and put OI columns are required for PCR."
            )
            return result

        ce = pd.to_numeric(chain[ce_col], errors="coerce")
        pe = pd.to_numeric(chain[pe_col], errors="coerce")

        if ce.isna().any() or pe.isna().any() or (ce < 0).any() or (pe < 0).any():
            result["warnings"].append(
                "Option OI is incomplete or invalid; PCR withheld."
            )
            return result

        total_ce = ce.sum()
        total_pe = pe.sum()

        if total_ce <= 0:
            result["warnings"].append(
                "Call OI total is zero; PCR unavailable."
            )
            return result

        pcr = float(total_pe / total_ce)
    if pcr is None:
        result["warnings"].append("Aggregate PCR unavailable; option-chain data not yet loaded or invalid.")
        return result

    result["available"] = True
    if pcr >= 1.20:
        result["score"] = 2
        result["reasons"].append("High aggregate PCR: bullish positioning evidence.")
    elif pcr >= 1.00:
        result["score"] = 1
        result["reasons"].append("Aggregate PCR shows mild bullish positioning.")
    elif pcr <= 0.80:
        result["score"] = -2
        result["reasons"].append("Low aggregate PCR: bearish positioning evidence.")
    elif pcr < 1.00:
        result["score"] = -1
        result["reasons"].append("Aggregate PCR shows mild bearish positioning.")
    else:
        result["reasons"].append("Aggregate PCR is neutral.")
    result["aggregate_pcr"] = pcr
    return result


# -----------------------------------------
# DATA FRESHNESS CHECK
# -----------------------------------------

def check_data_freshness(df, max_age_minutes=20):

    if df is None or df.empty:
        return False, "Technical data is missing."

    if "time" not in df.columns:
        return False, "Candle timestamp is unavailable."

    try:
        latest_time = pd.to_datetime(
            df["time"].iloc[-1],
            errors="coerce"
        )

        if pd.isna(latest_time):
            return False, "Invalid candle timestamp."

        now = pd.Timestamp.now(tz="Asia/Kolkata")

        if latest_time.tzinfo is None:
            latest_time = latest_time.tz_localize(
                "Asia/Kolkata"
            )
        else:
            latest_time = latest_time.tz_convert(
                "Asia/Kolkata"
            )

        age_minutes = (
            now - latest_time
        ).total_seconds() / 60

        # Do not flag future timestamps as stale.
        if age_minutes < -2:
            return False, "Candle timestamp is unexpectedly in the future."

        if age_minutes > max_age_minutes:
            return False, (
                f"Technical data is stale "
                f"({age_minutes:.0f} minutes old)."
            )

        return True, "Technical data is recent."

    except Exception:
        return False, "Unable to verify data freshness."


# -----------------------------------------
# COMBINED SIGNAL ENGINE
# -----------------------------------------

def generate_signal(
    technical_df,
    futures_result=None,
    options_result=None,
    risk_ok=False,
    max_data_age_minutes=20
):

    technical = evaluate_technical(
        technical_df
    )

    futures = evaluate_futures(
        futures_result
    )

    options = evaluate_options(
        options_result
    )

    freshness_ok, freshness_message = (
        check_data_freshness(
            technical_df,
            max_data_age_minutes
        )
    )

    total_score = (
        technical["score"]
        + futures["score"]
        + options["score"]
    )

    available_engines = sum([
        technical["available"],
        futures["available"],
        options["available"]
    ])

    reasons = (
        technical["reasons"]
        + futures["reasons"]
        + options["reasons"]
    )

    warnings = (
        technical["warnings"]
        + futures["warnings"]
        + options["warnings"]
    )

    warnings.append(freshness_message)

    # -------------------------------------
    # SAFETY CONDITIONS
    # -------------------------------------

    if not risk_ok:

        status = "NO TRADE"
        explanation = (
            "Risk controls have not been satisfied."
        )

    elif not freshness_ok:

        status = "WAIT"
        explanation = (
            "Fresh technical data is required."
        )

    elif available_engines < 2:

        status = "WAIT"
        explanation = (
            "At least two independent analysis "
            "engines are required."
        )

    # -------------------------------------
    # SIGNAL CLASSIFICATION
    # -------------------------------------

    elif total_score >= 5:

        status = "BUY SETUP"
        explanation = (
            "Multiple analysis engines show "
            "bullish evidence. Confirmation is still required."
        )

    elif total_score <= -5:

        status = "BEARISH SETUP"
        explanation = (
            "Multiple analysis engines show "
            "bearish evidence."
        )

    else:

        status = "WAIT"
        explanation = (
            "Signals are mixed or confirmation is insufficient."
        )

    # -------------------------------------
    # RESULT
    # -------------------------------------

    return {
        "status": status,
        "total_score": total_score,
        "available_engines": available_engines,
        "technical": technical,
        "futures": futures,
        "options": options,
        "reasons": reasons,
        "warnings": warnings,
        "explanation": explanation,
        "freshness_ok": freshness_ok,
        "risk_ok": risk_ok
    }
