"""Central, fail-safe coordinator for the seven intelligence domains.

This module combines evidence from existing engines. It does not place orders,
claim predictive certainty, infer news sentiment, or treat missing data as zero.
"""
from __future__ import annotations

from typing import Any

import signal_engine


def _is_dict(value: Any) -> bool:
    return isinstance(value, dict)


def _status_item(available: bool, status: str, detail: str = "") -> dict:
    return {
        "available": bool(available),
        "status": str(status),
        "detail": str(detail),
    }


def _regime_direction(regime_result: Any) -> str | None:
    if not _is_dict(regime_result):
        return None
    analysis = regime_result.get("analysis", regime_result)
    if not _is_dict(analysis):
        return None
    direction = str(analysis.get("direction", "")).upper().strip()
    if direction in {"BULLISH", "BEARISH", "NEUTRAL"}:
        return direction
    return None


def _mtf_direction(mtf_result: Any) -> str | None:
    if not _is_dict(mtf_result):
        return None
    combined = mtf_result.get("combined", mtf_result)
    if not _is_dict(combined):
        return None
    label = str(combined.get("overall_signal", "")).upper()
    if "INSUFFICIENT" in label:
        return None
    if "BULLISH" in label:
        return "BULLISH"
    if "BEARISH" in label:
        return "BEARISH"
    if "MIXED" in label or "SIDEWAYS" in label:
        return "NEUTRAL"
    return None


def _report_status(report: Any, default: str = "UNKNOWN") -> str:
    if not _is_dict(report):
        return default

    status = report.get("status") or report.get("overall_status", default)

    return str(status).upper().strip()


def _validation_is_red(report: Any) -> bool:
    if not _is_dict(report):
        return True
    status = _report_status(report)
    if status == "RED":
        return True
    # Support the nested report shape used by automated_validation_engine.
    nested = report.get("reports")
    if _is_dict(nested):
        return any(_report_status(item) == "RED" for item in nested.values())
    return False


def build_combined_intelligence(
    *,
    market_index: str,
    technical_df: Any,
    futures_result: Any = None,
    options_result: Any = None,
    options_index: str | None = None,
    regime_result: Any = None,
    mtf_result: Any = None,
    news_items: list | None = None,
    risk_result: Any = None,
    data_quality_report: Any = None,
    validation_report: Any = None,
    strategy_validation: Any = None,
    max_data_age_minutes: int = 20,
) -> dict:
    """Return an explainable combined decision and seven engine statuses.

    Options from a different index are excluded. News is context only because
    the current feed does not provide a validated impact/sentiment model.
    Regime and multi-timeframe results are confirmation gates, not extra score
    points, to reduce double-counting correlated price-derived indicators.
    """
    warnings: list[str] = []
    reasons: list[str] = []
    conflicts: list[str] = []

    # 1) Technical evidence.
    try:
        technical = signal_engine.evaluate_technical(technical_df)
    except Exception as exc:
        technical = {"score": 0, "available": False, "reasons": [],
                     "warnings": [f"Technical evaluation failed: {exc}"]}

    # 2) Derivatives evidence. Never mix option chains for another index.
    selected_options = options_result
    if options_index and market_index and options_index != market_index:
        selected_options = None
        warnings.append(
            f"Options evidence excluded: selected options index ({options_index}) "
            f"does not match dashboard index ({market_index})."
        )
    try:
        futures = signal_engine.evaluate_futures(futures_result)
    except Exception as exc:
        futures = {"score": 0, "available": False, "reasons": [],
                   "warnings": [f"Futures evaluation failed: {exc}"]}
    try:
        options = signal_engine.evaluate_options(selected_options)
    except Exception as exc:
        options = {"score": 0, "available": False, "reasons": [],
                   "warnings": [f"Options evaluation failed: {exc}"]}

    # 3) Market regime and multi-timeframe confirmation.
    regime_direction = _regime_direction(regime_result)
    mtf_direction = _mtf_direction(mtf_result)
    regime_available = regime_direction is not None
    mtf_available = mtf_direction is not None

    if regime_available and mtf_available:
        market_available = True
        market_status = "CONFIRMED" if (
            regime_direction == mtf_direction
            or "NEUTRAL" in (regime_direction, mtf_direction)
        ) else "CONFLICT"
        if market_status == "CONFLICT":
            conflicts.append(
                f"Market regime ({regime_direction}) disagrees with "
                f"multi-timeframe analysis ({mtf_direction})."
            )
    else:
        market_available = False
        market_status = "INCOMPLETE"
        warnings.append(
            "Market confirmation requires both a valid regime result and "
            "a valid multi-timeframe result."
        )

    # 4) News is intentionally non-directional until a validated impact model exists.
    valid_news_items = [item for item in (news_items or []) if _is_dict(item)]
    news_available = bool(valid_news_items)
    if news_available:
        warnings.append(
            "News headlines are displayed as context only; they are not scored "
            "as bullish or bearish evidence."
        )
    else:
        warnings.append("No market headlines are loaded; news confirmation is unavailable.")

    # 5) Risk is a hard gate. Require an explicit True, never truthiness.
    risk_ok = _is_dict(risk_result) and risk_result.get("risk_ok") is True
    if not risk_ok:
        warnings.append("Risk approval is absent or failed; trade setup is blocked.")

    # 6) Data quality and independent validation are hard safety gates.
    quality_status = _report_status(data_quality_report)
    quality_available = quality_status != "UNKNOWN"
    if not quality_available:
        warnings.append("Data-quality report is unavailable.")
    quality_block = quality_status in {"POOR", "RED", "FAIL", "FAILED"}

    validation_status = _report_status(validation_report)
    validation_available = validation_status != "UNKNOWN"
    validation_block = _validation_is_red(validation_report)
    if not validation_available:
        warnings.append("Independent validation report is unavailable.")
    elif validation_status == "AMBER":
        warnings.append("Independent validation has warnings; review them before relying on a setup.")

    # Technical candle freshness is checked independently from the display layer.
    try:
        freshness_ok, freshness_message = signal_engine.check_data_freshness(
            technical_df, max_age_minutes=max_data_age_minutes
        )
    except Exception as exc:
        freshness_ok, freshness_message = False, f"Freshness check failed: {exc}"
    if not freshness_ok:
        warnings.append(str(freshness_message))

    # 7) Strategy validation: module presence is not proof of a tested strategy.
    strategy_status = _report_status(strategy_validation, default="NOT RUN")
    strategy_passed = strategy_status in {"GREEN", "PASS", "PASSED", "VALIDATED"}
    if not strategy_passed:
        warnings.append(
            "Strategy/backtest validation has not been explicitly marked passed; "
            "paper-trade eligibility remains disabled."
        )

    # Do not count regime/MTF as extra score points: they reuse price-derived data.
    technical_score = int(technical.get("score", 0) or 0)
    futures_score = int(futures.get("score", 0) or 0)
    options_score = int(options.get("score", 0) or 0)
    total_score = technical_score + futures_score + options_score
    derivatives_available = bool(futures.get("available") or options.get("available"))

    if total_score >= 5:
        proposed_direction = "BULLISH"
        proposed_label = "BUY SETUP"
    elif total_score <= -5:
        proposed_direction = "BEARISH"
        proposed_label = "BEARISH SETUP"
    else:
        proposed_direction = "NEUTRAL"
        proposed_label = "WAIT"

    # Directional disagreement is a reason to abstain, not average away conflict.
    for source, direction in (("Market regime", regime_direction),
                              ("Multi-timeframe", mtf_direction)):
        if direction in {"BULLISH", "BEARISH"} and proposed_direction in {"BULLISH", "BEARISH"} and direction != proposed_direction:
            conflicts.append(
                f"{source} ({direction}) opposes the combined evidence ({proposed_direction})."
            )

    # Ordered fail-safe decision gates.
    if not risk_ok:
        decision = "NO TRADE"
        explanation = "The explicit cost-aware risk approval gate has not passed."
    elif not quality_available or quality_block or validation_block:
        decision = "WAIT"
        explanation = "Data-quality evidence is missing or a blocking validation fault was detected."
    elif not freshness_ok:
        decision = "WAIT"
        explanation = "Fresh technical market data is required before a setup can be considered."
    elif not technical.get("available") or not derivatives_available:
        decision = "WAIT"
        explanation = "Technical evidence and at least one valid derivatives source are required."
    elif not market_available:
        decision = "WAIT"
        explanation = "Market regime and multi-timeframe confirmation are both required."
    elif conflicts:
        decision = "WAIT"
        explanation = "The engines disagree; the system is abstaining rather than hiding the conflict."
    elif proposed_label == "WAIT":
        decision = "WAIT"
        explanation = "The combined directional evidence is below the decision threshold."
    else:
        decision = proposed_label
        explanation = "The required evidence and safety gates passed; this is a paper-review setup, not an order instruction."

    # Keep formal strategy approval separate from an explicitly experimental
    # paper-practice pathway. Practice may record simulated trades only when
    # every live-data, direction, quality, validation and risk gate passes.
    # It does not certify strategy performance or enable live orders.
    practice_only_eligible = bool(
        decision in {"BUY SETUP", "BEARISH SETUP"}
        and risk_ok
        and freshness_ok
        and quality_available
        and not quality_block
        and validation_available
        and not validation_block
        and technical.get("available")
        and derivatives_available
        and market_available
        and not conflicts
    )
    paper_trade_eligible = bool(practice_only_eligible and strategy_passed)

    if decision in {"BUY SETUP", "BEARISH SETUP"}:
        confidence = (
            "MEDIUM"
            if validation_status == "GREEN"
            and quality_status in {"GOOD", "GREEN"}
            else "LOW"
        )
    elif decision == "NO TRADE":
        confidence = "NOT APPLICABLE"
    else:
        confidence = "LOW"
    

    for group in (technical, futures, options):
        reasons.extend(group.get("reasons", []) or [])
        warnings.extend(group.get("warnings", []) or [])

    engines = {
        "1_market_intelligence": _status_item(
            market_available, market_status,
            f"Regime={regime_direction or 'unavailable'}; MTF={mtf_direction or 'unavailable'}"
        ),
        "2_technical_intelligence": _status_item(
            bool(technical.get("available")),
            "AVAILABLE" if technical.get("available") else "INSUFFICIENT",
            ", ".join(technical.get("evidence_groups", []))
        ),
        "3_derivatives_intelligence": _status_item(
            derivatives_available,
            "AVAILABLE" if derivatives_available else "INCOMPLETE",
            f"Futures={'available' if futures.get('available') else 'missing'}; "
            f"Options={'available' if options.get('available') else 'missing'}"
        ),
        "4_news_global_intelligence": _status_item(
            news_available,
            "HEADLINES ONLY" if news_available else "NOT LOADED",
            f"{len(valid_news_items)} publisher-attributed headline(s); not directionally scored"
        ),
        "5_risk_intelligence": _status_item(
            risk_ok, "APPROVED" if risk_ok else "BLOCKED",
            str(risk_result.get("message", "")) if _is_dict(risk_result) else "No risk result supplied"
        ),
        "6_strategy_validation": _status_item(
            strategy_passed,
            "VALIDATED" if strategy_passed else "NOT VALIDATED",
            "Only an explicit passing strategy-validation report enables paper-trade eligibility."
        ),
        "7_combined_intelligence": _status_item(
            True, decision, explanation
        ),
    }

    return {
        "decision": decision,
        "proposed_decision": proposed_label,
        "direction": proposed_direction,
        "confidence": confidence,
        "score": total_score,
        "score_components": {
            "technical": technical_score,
            "futures": futures_score,
            "options": options_score,
        },
        "paper_trade_eligible": paper_trade_eligible,
        "practice_only_eligible": practice_only_eligible,
        "strategy_validated": strategy_passed,
        "risk_ok": risk_ok,
        "freshness_ok": bool(freshness_ok),
        "quality_status": quality_status,
        "validation_status": validation_status,
        "market_confirmation": {
            "regime_direction": regime_direction,
            "multi_timeframe_direction": mtf_direction,
            "status": market_status,
        },
        "engines": engines,
        "reasons": reasons,
        "conflicts": conflicts,
        "warnings": list(dict.fromkeys(warnings)),
        "explanation": explanation,
        "safety_notice": "Read-only decision support. No live order placement. A setup is not a guaranteed prediction.",
    }
