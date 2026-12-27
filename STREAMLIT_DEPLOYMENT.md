# Streamlit deployment and durable paper journal

## Required Streamlit secrets

In Streamlit Community Cloud, open **App → Settings → Secrets** and add:

```toml
UPSTOX_ACCESS_TOKEN = "your-current-Upstox-access-token"
PAPER_DATABASE_URL = "postgresql://USER:PASSWORD@HOST:5432/DATABASE?sslmode=require"
```

Use a managed PostgreSQL database that you control. Create a dedicated database/user with access only to the paper-journal schema. Keep credentials out of GitHub, screenshots, chat messages and source files. Rotate the database password if it is ever exposed.

The app uses PostgreSQL whenever `PAPER_DATABASE_URL` is configured. The `trades` table and status index are created automatically. Back up the database using the provider's backup/point-in-time recovery settings.

## Local fallback

If `PAPER_DATABASE_URL` is absent, the app uses `data/paper_ledger.sqlite3`. This is suitable for local development only. Streamlit Cloud's local filesystem is not durable across all redeployments/restarts; the UI therefore warns when SQLite is active.

## Upstox feed acceptance

1. Save the access token in Streamlit Secrets.
2. Refresh the current NSE and BSE instrument masters.
3. Select the exact resolved instruments and connect the feed.
4. Confirm the status changes from **Resolved · awaiting first tick** to **LIVE · tick received** during an active session.
5. In PAPER, select an option contract and wait for a fresh, positive two-sided bid/ask quote with depth.
6. Verify entry is simulated at ask, manual/automatic exit at bid, charges/slippage are included, and the journal survives a full app restart.
7. In **JOURNAL**, click **CREATE RESTART TEST MARKER**. Reboot/restart the Streamlit app from Streamlit Cloud. Reopen **JOURNAL** and click **VERIFY AFTER RESTART**. A PASS confirms a marker written by the previous app process can be read by the new process using the configured database.
8. In **PAPER**, test a small one-lot simulation with a fresh two-sided quote. Confirm BUY uses ask plus slippage; manually SELL uses bid minus slippage; automatic stop-loss and target exits are recorded with charges; realised and unrealised net P&L update in the journal.
9. Navigate away from PAPER while a test position is open. The global live-feed refresh must continue to monitor its stop/target. Do not leave a test position open unattended; close it manually when safe.
10. On Android, confirm the **DASHBOARD SECTION** selector is touch-responsive, every section opens, tables fit the screen, and chart zoom/pan works. Repeat on a desktop browser if available.
11. In **BACKTESTING**, run **THREE-FOLD WALK-FORWARD VALIDATION** and inspect all three chronological forward windows. A FAIL or insufficient-data result is a valid research outcome; do not loosen thresholds to force a PASS.
12. Confirm no broker order is created. The dashboard must never send a live order.

A successful CI run is not proof of a live broker feed, contract availability, persistent database credentials or execution behaviour. Run this acceptance checklist with a valid Upstox account and a funded managed database before treating the deployment as accepted.
