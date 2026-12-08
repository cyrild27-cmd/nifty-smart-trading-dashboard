import ast
import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CRITICAL_MODULES = [
    "market_data", "technical_analysis", "futures_engine", "options_engine",
    "signal_engine", "risk_engine", "chart_engine",
]


def test_all_python_files_parse():
    files = list(ROOT.glob("*.py"))
    assert files, "No Python source files found"
    for path in files:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


def test_critical_engine_modules_import():
    for module_name in CRITICAL_MODULES:
        importlib.import_module(module_name)


def test_rebuilt_app_uses_options_engine_api():
    source = (ROOT / "app_rebuilt.py").read_text(encoding="utf-8")
    assert "options_engine.fetch_option_expiries" in source
    assert "options_engine.fetch_complete_option_analysis" in source
    assert 'requests.get(\n                "https://api.upstox.com/v2/option/chain"' not in source


def test_rebuilt_app_has_critical_module_gate():
    source = (ROOT / "app_rebuilt.py").read_text(encoding="utf-8")
    assert "CRITICAL_MODULES" in source
    assert "failed_critical" in source
    assert "SYSTEM INTEGRITY FAILURE" in source


def test_codespaces_launches_rebuilt_app():
    config = (ROOT / ".devcontainer" / "devcontainer.json").read_text(encoding="utf-8")
    assert '"app_rebuilt.py"' in config
    assert "streamlit run app_rebuilt.py" in config
    assert "streamlit run app.py" not in config


def test_python_runtime_is_pinned_to_311():
    assert (ROOT / "runtime.txt").read_text(encoding="utf-8").strip() == "python-3.11"


def test_zero_open_interest_does_not_create_support_or_resistance():
    import pandas as pd
    from options_engine import calculate_option_intelligence

    frame = pd.DataFrame({
        "strike": [22000.0, 22100.0, 22200.0],
        "CE_OI": [0, 0, 0],
        "PE_OI": [0, 0, 0],
    })
    result = calculate_option_intelligence(frame)
    assert result["potential_support"] is None
    assert result["potential_resistance"] is None
    assert result["aggregate_pcr"] is None


def test_missing_open_interest_remains_missing_during_chain_parsing():
    from options_engine import analyse_option_chain

    parsed = analyse_option_chain([{
        "strike_price": 22000,
        "call_options": {"market_data": {"ltp": 100}},
        "put_options": {"market_data": {"ltp": 110}},
    }])
    assert parsed.loc[0, "CE_OI"] is None
    assert parsed.loc[0, "PE_OI"] is None
