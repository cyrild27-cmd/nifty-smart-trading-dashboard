from datetime import datetime, timezone
from paper_execution import PaperPosition
from paper_ledger import PaperLedger

def test_ledger_persists_open_and_closed_trades(tmp_path):
    path=str(tmp_path/"ledger.sqlite3")
    ledger=PaperLedger(path)
    p=PaperPosition("t1","NSE_FO|x","BUY",25,100,90,130,datetime.now(timezone.utc).isoformat())
    ledger.record_open(p)
    assert ledger.trades("OPEN")[0]["trade_id"]=="t1"
    p.status="CLOSED"; p.net_pnl=250; p.exit_reason="TARGET"
    ledger.record_update(p)
    reopened=PaperLedger(path)
    assert reopened.summary()["realised_net_pnl"]==250
    assert reopened.summary()["closed_trades"]==1
