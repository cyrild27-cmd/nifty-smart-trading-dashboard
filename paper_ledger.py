"""Durable paper-trade journal with SQLite and optional PostgreSQL storage."""
from __future__ import annotations
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from paper_execution import PaperPosition, position_to_dict


class _ConnectionAdapter:
    def __init__(self, connection, postgres: bool):
        self.connection = connection
        self.postgres = postgres

    def execute(self, sql: str, params=()):
        if self.postgres:
            sql = sql.replace("?", "%s")
        return self.connection.execute(sql, params)


class PaperLedger:
    """Use PostgreSQL when PAPER_DATABASE_URL is configured; SQLite is local fallback."""
    def __init__(self, path: str | None = None):
        self.path = str(path or os.getenv("PAPER_DATABASE_URL") or "data/paper_ledger.sqlite3")
        self.is_postgres = self.path.startswith(("postgres://", "postgresql://"))
        if self.is_postgres:
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise RuntimeError("PostgreSQL journal requires psycopg; install project requirements.") from exc
            self._psycopg = psycopg
            self._dict_row = dict_row
        else:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS trades (
                trade_id TEXT PRIMARY KEY, instrument_key TEXT NOT NULL, status TEXT NOT NULL,
                payload TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS idx_trades_status ON trades(status)")
            db.execute("""CREATE TABLE IF NOT EXISTS paper_ledger_restart_checks (
                check_id TEXT PRIMARY KEY, created_at TEXT NOT NULL,
                created_boot_id TEXT NOT NULL, verified_at TEXT)""")

    @contextmanager
    def _connect(self):
        if self.is_postgres:
            raw = self._psycopg.connect(self.path, row_factory=self._dict_row, connect_timeout=10)
        else:
            raw = sqlite3.connect(self.path, timeout=15)
            raw.row_factory = sqlite3.Row
        db = _ConnectionAdapter(raw, self.is_postgres)
        try:
            yield db
            raw.commit()
        except Exception:
            raw.rollback()
            raise
        finally:
            raw.close()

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


    @property
    def backend_name(self) -> str:
        return "PostgreSQL" if self.is_postgres else "SQLite (local fallback)"

    def create_restart_probe(self, boot_id: str) -> str:
        """Persist a marker that must be verified by a later app process."""
        marker = str(uuid.uuid4())
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute(
                "INSERT INTO paper_ledger_restart_checks (check_id, created_at, created_boot_id, verified_at) VALUES (?,?,?,NULL)",
                (marker, now, str(boot_id)),
            )
        return marker

    def verify_restart_probe(self, current_boot_id: str) -> tuple[bool, str]:
        """Verify the newest pending marker from a different Streamlit process."""
        with self._connect() as db:
            row = db.execute(
                "SELECT check_id, created_boot_id FROM paper_ledger_restart_checks "
                "WHERE verified_at IS NULL ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
            if row is None:
                return False, "No pending restart marker exists. Create one before restarting the app."
            if str(row["created_boot_id"]) == str(current_boot_id):
                return False, "The app has not restarted since the marker was created. Restart Streamlit, then verify again."
            now = datetime.now(timezone.utc).isoformat()
            db.execute(
                "UPDATE paper_ledger_restart_checks SET verified_at=? WHERE check_id=?",
                (now, row["check_id"]),
            )
        return True, "PASS: a marker written by the previous app process survived the restart and was read by the new process."
