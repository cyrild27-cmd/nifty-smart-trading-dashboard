import math
import pandas as pd


def safe_float(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError, OverflowError):
        return None


def get_latest_technical_data(df):
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return None
    return df.iloc[-1]


def evaluate_technical(df):
    result = {"score": 0, "available": False, "reasons": [], "warnings": []}
    latest = get_latest_technical_data(df)
    if latest is None:
        result["warnings"].append("Technical candle data unavailable.")
        return result
    result["available"] = True
    close = safe_float(latest.get("close"))
    ema9, ema20, ema50, ema200 = [safe_float(latest.get(k)) for k in
                                  ("ema9", "ema20", "ema50", "ema200")]
    rsi = safe_float(latest.get("rsi14"))
    macd, macd_signal = safe_float(latest.get("macd")), safe_float(latest.get("macd_signal"))
    vwap, supertrend = safe_float(latest.get("vwap")), safe_float(latest.get("supertrend"))
    score = 0
    if all(x is not None for x in (close, ema9, ema20, ema50)):
        if close > ema9 > ema20 > ema50:
            score += 2; result["reasons"].append("Bullish EMA alignment.")
        elif close < ema9 < ema20 < ema50:
            score -= 2; result["reasons"].append("Bearish EMA alignment.")
        else:
            result["reasons"].append("EMA alignment is mixed.")
    else:
        result["warnings"].append("EMA structure incomplete.")
    if close is not None and ema200 is not None:
        score += 1 if close > ema200 else -1
        result["reasons"].append("Price is above EMA 200." if close > ema200 else "Price is below EMA 200.")
    if rsi is not None:
        if 50 < rsi < 70: score += 1; result["reasons"].append("RSI supports bullish momentum.")
        elif 30 < rsi < 50: score -= 1; result["reasons"].append("RSI indicates weak momentum.")
        elif rsi >= 70: result["warnings"].append("RSI is overbought.")
        elif rsi <= 30: result["warnings"].append("RSI is oversold.")
    if macd is not None and macd_signal is not None:
        score += 1 if macd > macd_signal else -1
        result["reasons"].append("MACD is above its signal line." if macd > macd_signal else "MACD is below its signal line.")
    if close is not None and vwap is not None:
        score += 1 if close > vwap else -1
        result["reasons"].append("Price is above VWAP." if close > vwap else "Price is below VWAP.")
    if close is not None and supertrend is not None:
        score += 1 if close > supertrend else -1
        result["reasons"].append("Supertrend is bullish." if close > supertrend else "Supertrend is bearish.")
    result["score"] = score
    return result


def evaluate_futures(futures_result):
    result = {"score": 0, "available": False, "reasons": [], "warnings": []}
    if not isinstance(futures_result, dict) or not futures_result:
        result["warnings"].append("Futures data unavailable."); return result
    data = futures_result.get("analysis", futures_result.get("intelligence", futures_result))
    if not isinstance(data, dict):
        result["warnings"].append("Invalid futures analysis format."); return result
    # A positioning label alone is insufficient: require price, OI, and their changes.
    required = ("price", "oi", "price_change", "oi_change")
    if any(safe_float(data.get(k)) is None for k in required):
        result["warnings"].append("Futures price/OI evidence is incomplete.")
        return result
    pc, oc = safe_float(data["price_change"]), safe_float(data["oi_change"])
    # Filter tiny changes as noise: both absolute and percentage changes are considered.
    pcp = safe_float(data.get("price_change_percent"))
    oip = safe_float(data.get("oi_change_percent"))
    if pcp is None or oip is None:
        result["warnings"].append("Futures percentage changes unavailable; positioning treated as indeterminate.")
        return result
    if abs(pcp) < 0.03 or abs(oip) < 0.10:
        result["available"] = True
        result["reasons"].append("Futures changes are below minimum confirmation thresholds; treated as neutral.")
        return result
    if oc > 0 and pc > 0: signal = "LONG BUILD-UP"
    elif oc > 0 and pc < 0: signal = "SHORT BUILD-UP"
    elif oc < 0 and pc > 0: signal = "SHORT COVERING"
    elif oc < 0 and pc < 0: signal = "LONG UNWINDING"
    else: signal = "NEUTRAL"
    score_map = {"LONG BUILD-UP": 2, "SHORT COVERING": 1, "SHORT BUILD-UP": -2, "LONG UNWINDING": -1}
    result["score"] = score_map.get(signal, 0)
    result["available"] = True
    result["reasons"].append("Futures signal: " + signal)
    return result


def evaluate_options(options_result):
    result = {"score": 0, "available": False, "reasons": [], "warnings": []}
    if not isinstance(options_result, dict) or not options_result:
        result["warnings"].append("Options data unavailable."); return result
    intelligence = options_result.get("intelligence", {})
    pcr = safe_float(intelligence.get("aggregate_pcr")) if isinstance(intelligence, dict) else None
    chain = options_result.get("data", options_result.get("option_chain"))
    if pcr is None and isinstance(chain, pd.DataFrame) and not chain.empty:
        ce_col = next((c for c in ("CE_OI", "CE OI") if c in chain.columns), None)
        pe_col = next((c for c in ("PE_OI", "PE OI") if c in chain.columns), None)
        if not ce_col or not pe_col:
            result["warnings"].append("Both call and put OI columns are required.")
            return result
        ce = pd.to_numeric(chain[ce_col], errors="coerce")
        pe = pd.to_numeric(chain[pe_col], errors="coerce")
        if ce.isna().any() or pe.isna().any() or (ce < 0).any() or (pe < 0).any():
            result["warnings"].append("Option OI is incomplete or invalid; PCR withheld.")
            return result
        total_ce, total_pe = ce.sum(), pe.sum()
        if total_ce <= 0:
            result["warnings"].append("Call OI total is zero; PCR unavailable.")
            return result
        pcr = float(total_pe / total_ce)
    if pcr is None or pcr < 0:
        result["warnings"].append("Aggregate PCR unavailable or invalid.")
        return result
    result["available"] = True
    if pcr >= 1.20: result["score"] = 2; result["reasons"].append("High aggregate PCR: bullish positioning evidence.")
    elif pcr >= 1.00: result["score"] = 1; result["reasons"].append("Aggregate PCR shows mild bullish positioning.")
    elif pcr <= 0.80: result["score"] = -2; result["reasons"].append("Low aggregate PCR: bearish positioning evidence.")
    else: result["score"] = -1; result["reasons"].append("Aggregate PCR shows mild bearish positioning.")
    result["aggregate_pcr"] = pcr
    return result


def check_data_freshness(df, max_age_minutes=20, now=None):
    if df is None or not isinstance(df, pd.DataFrame) or df.empty:
        return False, "Technical data is missing."
    if "time" not in df.columns:
        return False, "Candle timestamp is unavailable."
    try:
        latest = pd.Timestamp(df["time"].iloc[-1])
        if pd.isna(latest): return False, "Invalid candle timestamp."
        latest = latest.tz_localize("Asia/Kolkata") if latest.tzinfo is None else latest.tz_convert("Asia/Kolkata")
        current = pd.Timestamp.now(tz="Asia/Kolkata") if now is None else pd.Timestamp(now)
        current = current.tz_localize("Asia/Kolkata") if current.tzinfo is None else current.tz_convert("Asia/Kolkata")
        age = (current - latest).total_seconds() / 60
        if age < -2: return False, "Candle timestamp is unexpectedly in the future."
        if age > max_age_minutes: return False, f"Technical data is stale ({age:.0f} minutes old)."
        return True, "Technical data is recent."
    except Exception:
        return False, "Unable to verify data freshness."


def generate_signal(technical_df, futures_result=None, options_result=None,
                    risk_ok=False, max_data_age_minutes=20, now=None):
    technical = evaluate_technical(technical_df)
    futures = evaluate_futures(futures_result)
    options = evaluate_options(options_result)
    fresh, freshness_message = check_data_freshness(technical_df, max_data_age_minutes, now)
    components = (technical, futures, options)
    score = sum(x["score"] for x in components)
    available = sum(bool(x["available"]) for x in components)
    reasons = sum((x["reasons"] for x in components), [])
    warnings = sum((x["warnings"] for x in components), []) + [freshness_message]
    # All three core evidence streams are required; missing inputs never count as neutral evidence.
    if not risk_ok:
        status, explanation = "NO TRADE", "Risk approval is absent or risk controls have failed."
    elif not fresh:
        status, explanation = "WAIT", "Fresh technical data is required."
    elif available < 3:
        status, explanation = "WAIT", "Technical, futures and options evidence must all be available."
    elif score >= 5:
        status, explanation = "BULLISH SETUP — REVIEW ONLY", "Core engines show bullish evidence; paper validation and independent confirmation remain necessary."
    elif score <= -5:
        status, explanation = "BEARISH SETUP — REVIEW ONLY", "Core engines show bearish evidence; paper validation and independent confirmation remain necessary."
    else:
        status, explanation = "WAIT", "Signals are mixed or confirmation is insufficient."
    return {
        "status": status, "total_score": score, "available_engines": available,
        "technical": technical, "futures": futures, "options": options,
        "reasons": reasons, "warnings": warnings, "explanation": explanation,
        "freshness_ok": fresh, "risk_ok": bool(risk_ok),
        "all_core_engines_available": available == 3
    }
