"""Real per-index analysis pipeline using existing specialist engines.

Unavailable feeds are captured as engine errors; they are never replaced with
synthetic values. Risk and strategy gates remain blocked until separately
validated executable quotes and out-of-sample strategy approval are supplied.
"""
from __future__ import annotations

from typing import Any
from market_data import fetch_candle_data
from market_universe import list_indexes
from Market_Regime import detect_market_regime
from multi_timeframe_engine import analyse_multi_timeframe
from futures_engine import fetch_futures_analysis
from options_engine import fetch_option_expiries, fetch_complete_option_analysis
from data_quality_engine import check_data_quality
from automated_validation_engine import validate_candles
from combined_intelligence_engine import build_combined_intelligence
from market_news import fetch_market_news
from upstox_options import fetch_option_contracts, fetch_option_chain
from options_engine import analyse_option_chain, calculate_option_intelligence
from strategy_validation import validate_index_strategy_out_of_sample


DERIVATIVE_INDEX_NAMES = {"NIFTY 50", "BANK NIFTY", "SENSEX", "NIFTY FINANCIAL SERVICES", "NIFTY MIDCAP SELECT"}


def run_multi_index_analysis(token: str, resolved: dict[str, str],
                             *, max_risk: float = 7500.0) -> dict[str, dict[str, Any]]:
    """Run the seven-engine pipeline independently for each resolved index."""
    results = {}
    news = []
    try:
        news = fetch_market_news(max_items=8)
    except Exception:
        news = []

    specs = [s for s in list_indexes() if s.code in resolved]
    for spec in specs:
        context: dict[str, Any] = {}
        errors: dict[str, str] = {}
        try:
            candles = fetch_candle_data(token, resolved[spec.code], interval=5, lookback_days=25)
            if candles is None or candles.empty:
                raise RuntimeError("No validated index candles returned.")
            context["candles"] = candles
        except Exception as exc:
            errors["technical/market"] = f"{type(exc).__name__}: {exc}"
            results[spec.code] = {"index": spec.display_name, "decision": "WAIT",
                "direction": "NEUTRAL", "paper_trade_eligible": False,
                "practice_only_eligible": False, "engine_errors": errors,
                "reason": "Index candles unavailable; all downstream decisions are blocked."}
            continue

        try:
            regime = detect_market_regime(candles)
        except Exception as exc:
            regime = None
            errors["market_regime"] = f"{type(exc).__name__}: {exc}"
        try:
            mtf = analyse_multi_timeframe(candles)
        except Exception as exc:
            mtf = None
            errors["multi_timeframe"] = f"{type(exc).__name__}: {exc}"
        try:
            quality = check_data_quality(candles, instrument_type="index")
        except Exception as exc:
            quality = None
            errors["data_quality"] = f"{type(exc).__name__}: {exc}"
        try:
            validation = validate_candles(candles, instrument_type="index")
        except Exception as exc:
            validation = {"status": "RED", "issues": [str(exc)]}
            errors["independent_validation"] = f"{type(exc).__name__}: {exc}"

        futures = None
        options = None
        if spec.display_name in DERIVATIVE_INDEX_NAMES:
            try:
                futures = fetch_futures_analysis(token, spec.display_name, interval=5, lookback_days=25,
                    underlying_symbol={"NIFTY 50":"NIFTY","BANK NIFTY":"BANKNIFTY",
                      "SENSEX":"SENSEX","NIFTY FINANCIAL SERVICES":"FINNIFTY",
                      "NIFTY MIDCAP SELECT":"MIDCPNIFTY"}[spec.display_name],
                    exchange=spec.exchange)
            except Exception as exc:
                errors["futures"] = f"{type(exc).__name__}: {exc}"
            try:
                contracts = fetch_option_contracts(token, resolved[spec.code])
                expiries = sorted({str(row["_expiry_date"]) for row in contracts})
                if expiries:
                    chain = fetch_option_chain(token, resolved[spec.code], expiries[0])
                    option_df = analyse_option_chain(chain)
                    options = {"index_name": spec.display_name, "expiry": expiries[0],
                               "option_chain": option_df,
                               "intelligence": calculate_option_intelligence(option_df)}
            except Exception as exc:
                errors["options"] = f"{type(exc).__name__}: {exc}"

        # A market quote snapshot is not enough to approve execution. This
        # explicit false gate remains until a fresh subscribed option depth
        # quote is independently checked by the paper execution layer.
        risk = {"risk_ok": False, "message": "Awaiting independent live option quote, capital and aggregate-risk approval."}
        try:
            strategy = validate_index_strategy_out_of_sample(candles)
        except Exception as exc:
            strategy = {"status": "NOT RUN", "approved": False,
                        "message": f"Out-of-sample validation failed safely: {type(exc).__name__}: {exc}"}
            errors["strategy_validation"] = strategy["message"]
        try:
            report = build_combined_intelligence(
                market_index=spec.code, technical_df=candles,
                futures_result=futures, options_result=options, options_index=spec.code if options else None,
                regime_result=regime, mtf_result=mtf, news_items=news,
                risk_result=risk, data_quality_report=quality,
                validation_report=validation, strategy_validation=strategy,
            )
        except Exception as exc:
            report = {"decision":"WAIT","direction":"NEUTRAL","paper_trade_eligible":False,
                      "practice_only_eligible":False,"explanation":f"Combined engine failed closed: {exc}"}
            errors["combined"] = f"{type(exc).__name__}: {exc}"
        results[spec.code] = {
            "index": spec.display_name, "candles": len(candles),
            "latest_candle": str(candles["time"].iloc[-1]),
            "regime": regime, "multi_timeframe": mtf,
            "data_quality": quality, "validation": validation,
            "futures": futures, "options": options, "strategy_validation": strategy,
            "decision_report": report, "engine_errors": errors,
            "decision": report.get("decision", "WAIT"),
            "direction": report.get("direction", "NEUTRAL"),
            "paper_trade_eligible": False,
            "practice_only_eligible": bool(report.get("practice_only_eligible", False)),
        }
    return results
