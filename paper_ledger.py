"""SQLite-backed paper portfolio and journal; no broker order functions."""
from __future__ import annotations
import json, sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from paper_execution import PaperPosition, position_to_dict

class PaperLedger:
    def __init__(self, path: str = "data/paper_ledger.sqlite3"):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS trades (
                trade_id TEXT PRIMARY KEY, instrument_key TEXT NOT NULL, status TEXT NOT NULL,
                payload TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status)")
    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
    def record_open(self, position: PaperPosition) -> None:
        payload = position_to_dict(position)
        with self._connect() as db:
            db.execute("INSERT INTO trades VALUES (?,?,?,?,?,?)",
                (position.trade_id, position.instrument_key, position.status,
                 json.dumps(payload), position.entry_time, position.entry_time))
    def record_update(self, position: PaperPosition) -> None:
        payload = position_to_dict(position)
        with self._connect() as db:
            cur = db.execute("UPDATE trades SET status=?, payload=?, updated_at=? WHERE trade_id=?",
                (position.status, json.dumps(payload), position.exit_time or position.entry_time, position.trade_id))
            if cur.rowcount != 1:
                raise KeyError("Paper trade does not exist in the persistent ledger.")
    def trades(self, status: str | None = None) -> list[dict[str, Any]]:
        with self._connect() as db:
            if status:
                rows = db.execute("SELECT payload FROM trades WHERE status=? ORDER BY created_at DESC", (status,)).fetchall()
            else:
                rows = db.execute("SELECT payload FROM trades ORDER BY created_at DESC").fetchall()
        return [json.loads(row["payload"]) for row in rows]
    def summary(self) -> dict[str, float]:
        rows = self.trades()
        realised = sum(float(x.get("net_pnl", 0) or 0) for x in rows if x.get("status") == "CLOSED")
        open_count = sum(x.get("status") == "OPEN" for x in rows)
        return {"realised_net_pnl": realised, "closed_trades": sum(x.get("status") == "CLOSED" for x in rows),
                "open_trades": open_count}
