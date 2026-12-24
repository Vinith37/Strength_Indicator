import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from app.core.config import DB_PATH


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS watchlist (
                symbol TEXT PRIMARY KEY,
                added_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS custom_indicators (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                pane_type TEXT NOT NULL CHECK(pane_type IN ('overlay', 'oscillator')),
                color TEXT NOT NULL DEFAULT '#2962ff',
                code TEXT NOT NULL,
                params_json TEXT NOT NULL DEFAULT '{}',
                visible INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS saved_strategies (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                symbol TEXT NOT NULL,
                expiry TEXT,
                legs_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        # Seed default watchlist if empty
        count = conn.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0]
        if count == 0:
            now = datetime.now(timezone.utc).isoformat()
            defaults = [
                "RELIANCE",
                "TCS",
                "HDFCBANK",
                "INFY",
                "ICICIBANK",
                "SBIN",
                "BHARTIARTL",
                "ITC",
                "LT",
                "TATAMOTORS",
            ]
            conn.executemany(
                "INSERT OR IGNORE INTO watchlist(symbol, added_at) VALUES (?, ?)",
                [(s, now) for s in defaults],
            )
        # Seed one sample custom indicator if empty
        ind_count = conn.execute("SELECT COUNT(*) FROM custom_indicators").fetchone()[0]
        if ind_count == 0:
            now = datetime.now(timezone.utc).isoformat()
            conn.execute(
                """
                INSERT INTO custom_indicators (id, name, pane_type, color, code, params_json, visible, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "sample-dual-ema",
                    "EMA Ribbon Mid",
                    "overlay",
                    "#f59e0b",
                    "// Available: open, high, low, close, volume\n// Helpers: sma(arr, n), ema(arr, n), rsi(arr, n), stdev(arr, n), crossover(a, b), crossunder(a, b)\nconst fast = ema(close, params.fast ?? 9);\nconst slow = ema(close, params.slow ?? 21);\nreturn fast.map((v, i) => (v != null && slow[i] != null ? (v + slow[i]) / 2 : null));",
                    json.dumps({"fast": 9, "slow": 21}),
                    0,
                    now,
                    now,
                ),
            )
        conn.commit()


# --- Watchlist ---
def list_watchlist() -> list[str]:
    with _connect() as conn:
        rows = conn.execute("SELECT symbol FROM watchlist ORDER BY added_at ASC").fetchall()
        return [r["symbol"] for r in rows]


def add_watchlist_symbol(symbol: str) -> list[str]:
    sym = symbol.upper().strip()
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO watchlist(symbol, added_at) VALUES (?, ?)",
            (sym, now),
        )
        conn.commit()
    return list_watchlist()


def remove_watchlist_symbol(symbol: str) -> list[str]:
    sym = symbol.upper().strip()
    with _connect() as conn:
        conn.execute("DELETE FROM watchlist WHERE symbol = ?", (sym,))
        conn.commit()
    return list_watchlist()


# --- Custom Indicators ---
def _row_to_indicator(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "pane_type": row["pane_type"],
        "color": row["color"],
        "code": row["code"],
        "params": json.loads(row["params_json"] or "{}"),
        "visible": bool(row["visible"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_indicators() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM custom_indicators ORDER BY created_at DESC").fetchall()
        return [_row_to_indicator(r) for r in rows]


def upsert_indicator(payload: dict[str, Any], indicator_id: Optional[str] = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    ind_id = indicator_id or payload.get("id") or f"ind-{uuid.uuid4().hex[:8]}"
    with _connect() as conn:
        existing = conn.execute(
            "SELECT created_at FROM custom_indicators WHERE id = ?", (ind_id,)
        ).fetchone()
        created_at = existing["created_at"] if existing else now
        conn.execute(
            """
            INSERT INTO custom_indicators (id, name, pane_type, color, code, params_json, visible, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                pane_type = excluded.pane_type,
                color = excluded.color,
                code = excluded.code,
                params_json = excluded.params_json,
                visible = excluded.visible,
                updated_at = excluded.updated_at
            """,
            (
                ind_id,
                payload["name"],
                payload.get("pane_type", "overlay"),
                payload.get("color", "#2962ff"),
                payload["code"],
                json.dumps(payload.get("params", {})),
                1 if payload.get("visible", True) else 0,
                created_at,
                now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM custom_indicators WHERE id = ?", (ind_id,)).fetchone()
        return _row_to_indicator(row)


def delete_indicator(indicator_id: str) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM custom_indicators WHERE id = ?", (indicator_id,))
        conn.commit()
        return cur.rowcount > 0


# --- Strategies ---
def _row_to_strategy(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "symbol": row["symbol"],
        "expiry": row["expiry"],
        "legs": json.loads(row["legs_json"] or "[]"),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_strategies() -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM saved_strategies ORDER BY updated_at DESC").fetchall()
        return [_row_to_strategy(r) for r in rows]


def upsert_strategy(payload: dict[str, Any], strategy_id: Optional[str] = None) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    sid = strategy_id or payload.get("id") or f"strat-{uuid.uuid4().hex[:8]}"
    with _connect() as conn:
        existing = conn.execute(
            "SELECT created_at FROM saved_strategies WHERE id = ?", (sid,)
        ).fetchone()
        created_at = existing["created_at"] if existing else now
        conn.execute(
            """
            INSERT INTO saved_strategies (id, name, symbol, expiry, legs_json, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                name = excluded.name,
                symbol = excluded.symbol,
                expiry = excluded.expiry,
                legs_json = excluded.legs_json,
                updated_at = excluded.updated_at
            """,
            (
                sid,
                payload["name"],
                payload["symbol"].upper(),
                payload.get("expiry"),
                json.dumps(payload.get("legs", [])),
                created_at,
                now,
            ),
        )
        conn.commit()
        row = conn.execute("SELECT * FROM saved_strategies WHERE id = ?", (sid,)).fetchone()
        return _row_to_strategy(row)


def delete_strategy(strategy_id: str) -> bool:
    with _connect() as conn:
        cur = conn.execute("DELETE FROM saved_strategies WHERE id = ?", (strategy_id,))
        conn.commit()
        return cur.rowcount > 0
