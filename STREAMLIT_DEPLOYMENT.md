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
7. Confirm no broker order is created. The dashboard must never send a live order.

A successful CI run is not proof of a live broker feed, contract availability, persistent database credentials or execution behaviour. Run this acceptance checklist with a valid Upstox account and a funded managed database before treating the deployment as accepted.
