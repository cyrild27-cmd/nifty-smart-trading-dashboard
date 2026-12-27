"""Optional managed-PostgreSQL persistence integration test.

Set PAPER_DATABASE_URL only in a protected CI secret or local environment.
Never commit a real database URL.
"""
import os
import uuid
from datetime import datetime, timezone

import pytest

from paper_execution import PaperPosition
from paper_ledger import PaperLedger


def test_managed_postgres_survives_new_connections_and_updates():
    database_url = os.getenv("PAPER_DATABASE_URL", "").strip()
    if not database_url.startswith(("postgres://", "postgresql://")):
        pytest.skip("PAPER_DATABASE_URL is not configured for PostgreSQL integration testing.")

    trade_id = "integration-" + str(uuid.uuid4())
    ledger = PaperLedger(database_url)
    position = PaperPosition(
        trade_id, "TEST|PAPER|INTEGRATION", "BUY", 1, 100.0, 90.0, 130.0,
        datetime.now(timezone.utc).isoformat(),
    )
    try:
        ledger.record_open(position)
        reopened = PaperLedger(database_url)
        open_rows = [x for x in reopened.trades("OPEN") if x["trade_id"] == trade_id]
        assert len(open_rows) == 1

        position.status = "CLOSED"
        position.exit_price = 110.0
        position.exit_time = datetime.now(timezone.utc).isoformat()
        position.gross_pnl = 10.0
        position.net_pnl = 9.0
        position.exit_reason = "INTEGRATION_TEST"
        reopened.record_update(position)

        after_update = PaperLedger(database_url)
        found = [x for x in after_update.trades() if x["trade_id"] == trade_id]
        assert len(found) == 1
        assert found[0]["status"] == "CLOSED"
        assert found[0]["net_pnl"] == 9.0
    finally:
        with ledger._connect() as db:
            db.execute("DELETE FROM trades WHERE trade_id=?", (trade_id,))
