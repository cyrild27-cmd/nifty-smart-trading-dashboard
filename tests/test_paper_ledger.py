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


def test_restart_probe_requires_new_process_and_survives_reopen(tmp_path):
    path = str(tmp_path / "ledger.sqlite3")
    first_process = PaperLedger(path)
    marker = first_process.create_restart_probe("boot-before-restart")

    same_process = PaperLedger(path)
    ok, message = same_process.verify_restart_probe("boot-before-restart")
    assert not ok
    assert "not restarted" in message.lower()

    after_restart = PaperLedger(path)
    ok, message = after_restart.verify_restart_probe("boot-after-restart")
    assert ok
    assert "survived the restart" in message.lower()
