import pandas as pd

import combined_intelligence_engine as engine


def _inputs():
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    candles = pd.DataFrame([{
        "time": now,
        "close": 25000.0,
        "ema9": 25010.0,
        "ema20": 25005.0,
        "ema50": 24990.0,
        "ema200": 24900.0,
        "rsi14": 60.0,
        "macd": 12.0,
        "macd_signal": 10.0,
        "vwap": 24995.0,
        "supertrend": 24980.0,
    }])
    return {
        "market_index": "NIFTY 50",
        "technical_df": candles,
        "futures_result": {"market_signal": "LONG BUILD-UP"},
        "options_result": {"intelligence": {"aggregate_pcr": 1.25}},
        "options_index": "NIFTY 50",
        "regime_result": {"analysis": {"direction": "BULLISH"}},
        "mtf_result": {"combined": {"overall_signal": "STRONG BULLISH ALIGNMENT"}},
        "news_items": [{"headline": "Publisher headline", "publisher": "Example"}],
        "risk_result": {"risk_ok": True, "message": "Within risk limit"},
        "data_quality_report": {"status": "GOOD", "score": 100},
        "validation_report": {"status": "GREEN"},
    }


def test_bullish_setup_requires_all_safety_gates():
    result = engine.build_combined_intelligence(**_inputs())
    assert result["decision"] == "BUY SETUP"
    assert result["risk_ok"] is True
    assert result["freshness_ok"] is True
    assert result["paper_trade_eligible"] is False  # strategy validation not supplied
    assert result["practice_only_eligible"] is True  # isolated simulation practice is allowed
    assert result["strategy_validated"] is False
    assert len(result["engines"]) == 7



def test_practice_mode_still_requires_all_safety_gates():
    args = _inputs()
    args["risk_result"] = {"risk_ok": False}
    result = engine.build_combined_intelligence(**args)
    assert result["practice_only_eligible"] is False

    args = _inputs()
    args["validation_report"] = {"status": "RED"}
    result = engine.build_combined_intelligence(**args)
    assert result["practice_only_eligible"] is False

    args = _inputs()
    args["strategy_validation"] = {"status": "PASSED"}
    result = engine.build_combined_intelligence(**args)
    assert result["practice_only_eligible"] is True
    assert result["paper_trade_eligible"] is True

def test_risk_failure_blocks_trade():
    args = _inputs()
    args["risk_result"] = {"risk_ok": False}
    result = engine.build_combined_intelligence(**args)
    assert result["decision"] == "NO TRADE"
    assert result["confidence"] == "NOT APPLICABLE"


def test_poor_data_quality_blocks_setup():
    args = _inputs()
    args["data_quality_report"] = {"status": "POOR"}
    result = engine.build_combined_intelligence(**args)
    assert result["decision"] == "WAIT"


def test_red_validation_blocks_setup():
    args = _inputs()
    args["validation_report"] = {"status": "RED"}
    result = engine.build_combined_intelligence(**args)
    assert result["decision"] == "WAIT"


def test_opposing_market_confirmations_cause_abstention():
    args = _inputs()
    args["mtf_result"] = {"combined": {"overall_signal": "STRONG BEARISH ALIGNMENT"}}
    result = engine.build_combined_intelligence(**args)
    assert result["decision"] == "WAIT"
    assert result["conflicts"]


def test_options_for_different_index_are_excluded():
    args = _inputs()
    args["options_index"] = "BANK NIFTY"
    result = engine.build_combined_intelligence(**args)
    assert result["score_components"]["options"] == 0
    assert any("does not match" in warning for warning in result["warnings"])


def test_news_is_never_scored_as_directional_evidence():
    args = _inputs()
    result_with_news = engine.build_combined_intelligence(**args)
    args["news_items"] = [{"headline": "Strong bullish headline"}]
    result_with_headline = engine.build_combined_intelligence(**args)
    assert result_with_news["score"] == result_with_headline["score"]


def test_missing_market_confirmation_causes_wait():
    args = _inputs()
    args["regime_result"] = None
    result = engine.build_combined_intelligence(**args)
    assert result["decision"] == "WAIT"


def test_strategy_must_explicitly_pass_before_paper_trade_eligibility():
    args = _inputs()
    args["strategy_validation"] = {"status": "PASSED"}
    result = engine.build_combined_intelligence(**args)
    assert result["decision"] == "BUY SETUP"
    assert result["paper_trade_eligible"] is True



def test_stale_technical_data_causes_wait(monkeypatch):
    args = _inputs()

    monkeypatch.setattr(
        engine.signal_engine,
        "check_data_freshness",
        lambda df, max_age_minutes=20: (
            False,
            "Technical data is stale (120 minutes old)."
        )
    )

    result = engine.build_combined_intelligence(**args)

    assert result["decision"] == "WAIT"
    assert result["freshness_ok"] is False
    assert any(
        "stale" in warning.lower()
        for warning in result["warnings"]
    )



def test_missing_quality_report_causes_wait():
    args = _inputs()
    args["data_quality_report"] = None
    result = engine.build_combined_intelligence(**args)
    assert result["decision"] == "WAIT"
