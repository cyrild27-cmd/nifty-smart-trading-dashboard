import sqlite3
import json
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd


# =========================================
# TRADE JOURNAL DATABASE
# =========================================

IST = ZoneInfo("Asia/Kolkata")

DATABASE_PATH = Path(__file__).parent / "trading_journal.db"


def get_connection():

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=30
    )

    connection.row_factory = sqlite3.Row

    return connection


# =========================================
# 1. INITIALISE DATABASE
# =========================================

def initialize_database():

    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS paper_trades (

                trade_id TEXT PRIMARY KEY,

                symbol TEXT NOT NULL,

                instrument_type TEXT,

                side TEXT,

                entry_time TEXT,

                entry_price REAL,

                quantity INTEGER,

                stop_loss REAL,

                target_price REAL,

                exit_time TEXT,

                exit_price REAL,

                status TEXT,

                gross_pnl REAL DEFAULT 0,

                brokerage REAL DEFAULT 0,

                slippage REAL DEFAULT 0,

                net_pnl REAL DEFAULT 0,

                notes TEXT,

                exit_reason TEXT,

                updated_at TEXT
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS journal_notes (

                note_id INTEGER PRIMARY KEY AUTOINCREMENT,

                trade_id TEXT,

                note TEXT NOT NULL,

                created_at TEXT NOT NULL
            )
        """)

        connection.commit()

    return True


# =========================================
# PAPER ACCOUNT CAPITAL
# =========================================

def get_initial_capital(default=100000.0):
    """Return the persistent virtual starting balance, creating it once."""
    initialize_database()
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS paper_account (
                account_id INTEGER PRIMARY KEY CHECK (account_id = 1),
                initial_capital REAL NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        row = connection.execute(
            "SELECT initial_capital FROM paper_account WHERE account_id = 1"
        ).fetchone()
        if row is None:
            value = float(default)
            if value <= 0:
                raise ValueError("Initial virtual capital must be positive.")
            connection.execute(
                "INSERT INTO paper_account (account_id, initial_capital, updated_at) VALUES (1, ?, ?)",
                (value, datetime.now(IST).isoformat())
            )
            connection.commit()
            return value
        return float(row["initial_capital"])


def set_initial_capital(amount):
    """Set the virtual starting balance only before the first trade."""
    value = float(amount)
    if value <= 0:
        raise ValueError("Initial virtual capital must be positive.")
    initialize_database()
    with get_connection() as connection:
        existing = connection.execute(
            "SELECT COUNT(*) AS n FROM paper_trades"
        ).fetchone()["n"]
        if int(existing) > 0:
            raise ValueError("Starting capital is locked after the first paper trade.")
        connection.execute("""
            CREATE TABLE IF NOT EXISTS paper_account (
                account_id INTEGER PRIMARY KEY CHECK (account_id = 1),
                initial_capital REAL NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        connection.execute("""
            INSERT INTO paper_account (account_id, initial_capital, updated_at)
            VALUES (1, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                initial_capital=excluded.initial_capital,
                updated_at=excluded.updated_at
        """, (value, datetime.now(IST).isoformat()))
        connection.commit()
    return value


# =========================================
# 2. SAVE A PAPER TRADE
# =========================================

def save_trade(trade):

    if not isinstance(trade, dict):
        raise ValueError("Trade must be a dictionary.")

    required = [
        "trade_id",
        "symbol",
        "entry_price",
        "quantity",
        "status"
    ]

    for field in required:

        if trade.get(field) is None:
            raise ValueError(
                f"Missing required trade field: {field}"
            )

    initialize_database()

    now = datetime.now(IST).isoformat()

    fields = [
        "trade_id",
        "symbol",
        "instrument_type",
        "side",
        "entry_time",
        "entry_price",
        "quantity",
        "stop_loss",
        "target_price",
        "exit_time",
        "exit_price",
        "status",
        "gross_pnl",
        "brokerage",
        "slippage",
        "net_pnl",
        "notes",
        "exit_reason"
    ]

    values = []

    for field in fields:

        value = trade.get(field)

        if isinstance(value, (datetime, pd.Timestamp)):
            value = value.isoformat()

        values.append(value)

    values.append(now)

    placeholders = ", ".join(
        ["?"] * len(values)
    )

    columns = ", ".join(
        fields + ["updated_at"]
    )

    updates = ", ".join(
        f"{field}=excluded.{field}"
        for field in fields
        if field != "trade_id"
    )

    query = f"""
        INSERT INTO paper_trades ({columns})
        VALUES ({placeholders})
        ON CONFLICT(trade_id)
        DO UPDATE SET
        {updates},
        updated_at=excluded.updated_at
    """

    with get_connection() as connection:

        connection.execute(
            query,
            values
        )

        connection.commit()

    return True


# =========================================
# 3. GET ALL PAPER TRADES
# =========================================

def get_all_trades():

    initialize_database()

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM paper_trades
            ORDER BY entry_time DESC
        """).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# =========================================
# 4. GET OPEN TRADES
# =========================================

def get_open_trades():

    initialize_database()

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM paper_trades
            WHERE status = 'OPEN'
            ORDER BY entry_time DESC
        """).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# =========================================
# 5. GET CLOSED TRADES
# =========================================

def get_closed_trades():

    initialize_database()

    with get_connection() as connection:

        rows = connection.execute("""
            SELECT *
            FROM paper_trades
            WHERE status = 'CLOSED'
            ORDER BY exit_time DESC
        """).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# =========================================
# 6. GET A PARTICULAR TRADE
# =========================================

def get_trade_by_id(trade_id):

    initialize_database()

    with get_connection() as connection:

        row = connection.execute("""
            SELECT *
            FROM paper_trades
            WHERE trade_id = ?
        """, (str(trade_id),)).fetchone()

    if row is None:
        return None

    return dict(row)


# =========================================
# 7. ADD JOURNAL NOTE
# =========================================

def add_journal_note(
    note,
    trade_id=None
):

    if not note or not str(note).strip():
        raise ValueError("Journal note cannot be empty.")

    initialize_database()

    created_at = datetime.now(IST).isoformat()

    with get_connection() as connection:

        connection.execute("""
            INSERT INTO journal_notes (
                trade_id,
                note,
                created_at
            )
            VALUES (?, ?, ?)
        """, (
            trade_id,
            str(note).strip(),
            created_at
        ))

        connection.commit()

    return True


# =========================================
# 8. GET JOURNAL NOTES
# =========================================

def get_journal_notes(trade_id=None):

    initialize_database()

    with get_connection() as connection:

        if trade_id:

            rows = connection.execute("""
                SELECT *
                FROM journal_notes
                WHERE trade_id = ?
                ORDER BY created_at DESC
            """, (str(trade_id),)).fetchall()

        else:

            rows = connection.execute("""
                SELECT *
                FROM journal_notes
                ORDER BY created_at DESC
            """).fetchall()

    return [
        dict(row)
        for row in rows
    ]


# =========================================
# 9. JOURNAL PERFORMANCE SUMMARY
# =========================================

def get_journal_summary():

    trades = get_all_trades()

    if not trades:

        return {
            "total_trades": 0,
            "open_trades": 0,
            "closed_trades": 0,
            "winning_trades": 0,
            "losing_trades": 0,
            "net_pnl": 0.0,
            "win_rate": 0.0
        }

    df = pd.DataFrame(trades)

    closed = df[
        df["status"] == "CLOSED"
    ].copy()

    open_count = int(
        (df["status"] == "OPEN").sum()
    )

    closed["net_pnl"] = pd.to_numeric(
        closed["net_pnl"],
        errors="coerce"
    ).fillna(0)

    wins = closed[
        closed["net_pnl"] > 0
    ]

    losses = closed[
        closed["net_pnl"] < 0
    ]

    closed_count = len(closed)

    win_rate = (
        len(wins) / closed_count * 100
        if closed_count
        else 0
    )

    return {
        "total_trades": len(df),
        "open_trades": open_count,
        "closed_trades": closed_count,
        "winning_trades": len(wins),
        "losing_trades": len(losses),
        "net_pnl": round(
            closed["net_pnl"].sum(), 2
        ),
        "win_rate": round(win_rate, 2)
    }


# =========================================
# 10. EXPORT TRADING JOURNAL
# =========================================

def export_journal_csv():

    trades = get_all_trades()

    if not trades:
        return None

    df = pd.DataFrame(trades)

    return df.to_csv(
        index=False
    ).encode("utf-8")


# =========================================
# 11. DATABASE BACKUP
# =========================================

def backup_database(backup_path=None):

    initialize_database()

    if backup_path is None:

        timestamp = datetime.now(
            IST
        ).strftime("%Y%m%d_%H%M%S")

        backup_path = (
            DATABASE_PATH.parent
            / f"trading_journal_backup_{timestamp}.db"
        )

    backup_path = Path(backup_path)

    with get_connection() as source:

        with sqlite3.connect(backup_path) as destination:

            source.backup(destination)

    return str(backup_path)
