from market_news import assess_market_impact


def test_rising_crude_is_cautiously_negative():
    result = assess_market_impact("Brent crude oil prices surge")
    assert result["impact"] == "NEGATIVE"
    assert result["confidence"] == "MEDIUM"


def test_falling_crude_is_cautiously_positive():
    result = assess_market_impact("Crude oil prices fall sharply")
    assert result["impact"] == "POSITIVE"


def test_rising_inflation_is_negative():
    result = assess_market_impact("India inflation rises")
    assert result["impact"] == "NEGATIVE"


def test_unmatched_headline_stays_uncertain():
    result = assess_market_impact("Major company announces a new office")
    assert result["impact"] == "UNCERTAIN"
    assert result["confidence"] == "LOW"


def test_news_assessment_never_claims_trade_signal():
    result = assess_market_impact("RBI announces rate cut")
    assert "not a BUY/SELL signal" in result["disclaimer"]
