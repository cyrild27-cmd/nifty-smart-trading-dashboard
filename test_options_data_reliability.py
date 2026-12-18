import pandas as pd
from options_engine import _parse_expiry_date, calculate_option_intelligence


def test_option_expiry_parses_epoch_milliseconds():
    expected = pd.Timestamp("2026-12-31").date()
    epoch_ms = int(pd.Timestamp("2026-12-31", tz="UTC").timestamp() * 1000)
    assert _parse_expiry_date(epoch_ms) == expected


def test_option_expiry_parses_iso_date():
    assert _parse_expiry_date("2026-12-31") == pd.Timestamp("2026-12-31").date()


def test_missing_oi_does_not_become_zero_in_aggregate_pcr_or_max_pain():
    df = pd.DataFrame({
        "strike": [25000, 25100, 25200],
        "CE_OI": [1000, None, 500],
        "PE_OI": [800, 900, 700],
    })
    result = calculate_option_intelligence(df)
    assert result["aggregate_pcr"] is None
    assert result["max_pain"] is None
    assert result["ce_oi_complete"] is False
    assert result["pe_oi_complete"] is True


def test_complete_oi_still_calculates_pcr_support_resistance_and_max_pain():
    df = pd.DataFrame({
        "strike": [25000, 25100, 25200],
        "CE_OI": [1000, 800, 500],
        "PE_OI": [500, 900, 1200],
    })
    result = calculate_option_intelligence(df)
    assert result["aggregate_pcr"] == 2600 / 2300
    assert result["potential_support"] == 25200.0
    assert result["potential_resistance"] == 25000.0
    assert result["max_pain"] in [25000.0, 25100.0, 25200.0]
