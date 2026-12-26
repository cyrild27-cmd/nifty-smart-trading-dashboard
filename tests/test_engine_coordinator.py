from engine_coordinator import coordinate_indices

def test_missing_inputs_never_produce_signal_or_paper_eligibility():
    calls=[]
    result=coordinate_indices({"NIFTY50":{},"SENSEX":{"technical":{}}},lambda **kw:calls.append(kw) or {"decision":"BUY SETUP"})
    assert not calls
    assert all(x["decision"]=="WAIT" for x in result.values())
    assert all(not x["paper_trade_eligible"] for x in result.values())

def test_complete_context_is_evaluated_independently():
    seen=[]
    def evaluator(index, **context):
        seen.append(index)
        return {"decision":"WAIT","paper_trade_eligible":False}
    contexts={name:{engine:{"index":name} for engine in ("market_regime","technical","derivatives","news_global","risk","strategy_validation")} for name in ("NIFTY50","SENSEX")}
    result=coordinate_indices(contexts,evaluator)
    assert seen==["NIFTY50","SENSEX"]
    assert set(result)=={"NIFTY50","SENSEX"}
