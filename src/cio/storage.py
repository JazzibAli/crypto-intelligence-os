"""Storage: an untouched raw archive on disk plus a small SQLite database.

Layers
------
1. Raw archive (JSON files). Never overwritten, never edited.
2. SQLite tables holding validated, normalized records. Every row points back to
   its raw file, so any number can be traced to the exact response it came from.

Mock and live data use different folders (see ``cio.pipeline``) so they can never mix.
"""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from cio.core.exceptions import CIOError
from cio.core.timeutil import to_iso
from cio.records import DailyPoint, Issue, MarketSnapshot, RawResponse

SCHEMA_VERSION = 2  # 1: runs, snapshots, history, issues. 2: adds token_unlocks

SCHEMA = """
CREATE TABLE IF NOT EXISTS ingestion_runs (
    run_id TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    is_mock INTEGER NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    status TEXT NOT NULL,
    api_calls INTEGER NOT NULL DEFAULT 0,
    assets_requested INTEGER NOT NULL DEFAULT 0,
    snapshots_stored INTEGER NOT NULL DEFAULT 0,
    history_rows_stored INTEGER NOT NULL DEFAULT 0,
    history_ok INTEGER NOT NULL DEFAULT 0,
    history_failed INTEGER NOT NULL DEFAULT 0,
    history_current INTEGER NOT NULL DEFAULT 0,
    history_skipped INTEGER NOT NULL DEFAULT 0,
    note TEXT
);

CREATE TABLE IF NOT EXISTS market_snapshots (
    provider TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    collected_at TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES ingestion_runs (run_id),
    symbol TEXT,
    name TEXT,
    currency TEXT NOT NULL,
    price REAL,
    market_cap REAL,
    volume_24h REAL,
    market_cap_rank INTEGER,
    fully_diluted_valuation REAL,
    circulating_supply REAL,
    total_supply REAL,
    max_supply REAL,
    event_time TEXT,
    quality_status TEXT NOT NULL,
    is_mock INTEGER NOT NULL,
    raw_file TEXT NOT NULL,
    PRIMARY KEY (provider, asset_id, collected_at)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_time ON market_snapshots (provider, collected_at);

CREATE TABLE IF NOT EXISTS daily_history (
    provider TEXT NOT NULL,
    asset_id TEXT NOT NULL,
    date TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    currency TEXT NOT NULL,
    price REAL NOT NULL,
    market_cap REAL,
    volume REAL,
    collected_at TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES ingestion_runs (run_id),
    quality_status TEXT NOT NULL,
    is_mock INTEGER NOT NULL,
    raw_file TEXT NOT NULL,
    PRIMARY KEY (provider, asset_id, date)
);

CREATE TABLE IF NOT EXISTS data_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES ingestion_runs (run_id),
    provider TEXT NOT NULL,
    kind TEXT NOT NULL,
    asset_id TEXT,
    severity TEXT NOT NULL,
    code TEXT NOT NULL,
    message TEXT NOT NULL,
    raw_file TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_issues_run ON data_issues (run_id);

CREATE TABLE IF NOT EXISTS token_unlocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_id TEXT NOT NULL,
    unlock_date TEXT NOT NULL,
    token_amount REAL NOT NULL CHECK (token_amount > 0),
    source_url TEXT NOT NULL,
    note TEXT,
    entered_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'user-entered, unverified'
);
CREATE INDEX IF NOT EXISTS idx_unlocks_asset ON token_unlocks (asset_id, unlock_date);
"""


class StorageError(CIOError):
    """The raw archive or database could not be used safely."""


_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def _file_name(name: str) -> str:
    cleaned = _SAFE.sub("_", name).strip(".") or "item"
    if cleaned != name:  # keep different names from colliding after cleaning
        cleaned += "-" + hashlib.sha1(name.encode("utf-8")).hexdigest()[:8]
    return cleaned


safe_file_name = _file_name


class RawArchive:
    """Saves every provider response exactly once. Existing files are never overwritten."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def save(self, run_id: str, raw: RawResponse) -> Path:
        folder = self.root / raw.provider / raw.kind / run_id
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{_file_name(raw.name)}.json"
        envelope = {
            "envelope_version": 1,
            "provider": raw.provider,
            "kind": raw.kind,
            "is_mock": raw.is_mock,
            "request": {"method": "GET", "url": raw.url, "params": raw.params},
            "fetched_at": to_iso(raw.fetched_at),
            "http_status": raw.http_status,
            "body": raw.body,  # the parsed response, content unchanged
        }
        try:
            with path.open("x", encoding="utf-8") as handle:  # "x" refuses to overwrite
                json.dump(envelope, handle, ensure_ascii=False)
        except FileExistsError:
            raise StorageError(f"raw file already exists and will not be overwritten: {path}") from None
        return path


class Database:
    """The SQLite database for one data mode (mock or live)."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def open(self) -> sqlite3.Connection:
        """Open the database, creating or checking the schema."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            conn.close()
            raise StorageError("this database was made by a newer version of the project")
        if version < SCHEMA_VERSION:
            conn.executescript(SCHEMA)
            conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()
        return conn

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Open, commit on success, roll back on error, always close."""
        conn = self.open()
        try:
            yield conn
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.close()

    # ---- writing ------------------------------------------------------------------

    def run_exists(self, conn, run_id: str) -> bool:
        return conn.execute("SELECT 1 FROM ingestion_runs WHERE run_id=?", (run_id,)).fetchone() is not None

    def start_run(self, conn, run_id: str, provider: str, is_mock: bool, started_at: datetime, requested: int) -> None:
        conn.execute(
            "INSERT INTO ingestion_runs (run_id, provider, is_mock, started_at, status, assets_requested) "
            "VALUES (?, ?, ?, ?, 'running', ?)",
            (run_id, provider, int(is_mock), to_iso(started_at), requested),
        )
        conn.commit()

    def finish_run(self, conn, run_id: str, *, finished_at: datetime, status: str, api_calls: int,
                   snapshots: int, history_rows: int, history_ok: int, history_failed: int,
                   history_current: int, history_skipped: int, note: str | None) -> None:
        conn.execute(
            "UPDATE ingestion_runs SET finished_at=?, status=?, api_calls=?, snapshots_stored=?, "
            "history_rows_stored=?, history_ok=?, history_failed=?, history_current=?, "
            "history_skipped=?, note=? WHERE run_id=?",
            (to_iso(finished_at), status, api_calls, snapshots, history_rows, history_ok,
             history_failed, history_current, history_skipped, note, run_id),
        )
        conn.commit()

    def add_snapshots(self, conn, items: Iterable[tuple[MarketSnapshot, str]], run_id: str) -> int:
        rows = [
            (s.provider, s.asset_id, to_iso(s.collected_at), run_id, s.symbol, s.name, s.currency,
             s.price, s.market_cap, s.volume_24h, s.market_cap_rank, s.fully_diluted_valuation,
             s.circulating_supply, s.total_supply, s.max_supply,
             to_iso(s.event_time) if s.event_time else None, s.quality_status, int(s.is_mock), raw_file)
            for s, raw_file in items
        ]
        conn.executemany(
            "INSERT INTO market_snapshots VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows
        )
        conn.commit()
        return len(rows)

    def add_history(self, conn, points: Iterable[DailyPoint], run_id: str, raw_file: str) -> int:
        """Insert daily points. A date that already exists is replaced (no duplicates)."""
        rows = [
            (p.provider, p.asset_id, p.date.isoformat(), to_iso(p.observed_at), p.currency, p.price,
             p.market_cap, p.volume, to_iso(p.collected_at), run_id, p.quality_status, int(p.is_mock), raw_file)
            for p in points
        ]
        conn.executemany(
            "INSERT INTO daily_history VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT (provider, asset_id, date) DO UPDATE SET "
            "observed_at=excluded.observed_at, price=excluded.price, market_cap=excluded.market_cap, "
            "volume=excluded.volume, collected_at=excluded.collected_at, run_id=excluded.run_id, "
            "quality_status=excluded.quality_status, raw_file=excluded.raw_file",
            rows,
        )
        conn.commit()
        return len(rows)

    def add_issues(self, conn, run_id: str, provider: str, kind: str, issues: Iterable[Issue],
                   raw_file: str | None, created_at: datetime) -> int:
        """Store warnings and errors. ("info" findings are only logged.)"""
        rows = [
            (run_id, provider, kind, i.asset_id, i.severity, i.code, i.message, raw_file, to_iso(created_at))
            for i in issues
            if i.severity in ("warning", "error")
        ]
        conn.executemany(
            "INSERT INTO data_issues (run_id, provider, kind, asset_id, severity, code, message, raw_file, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            rows,
        )
        conn.commit()
        return len(rows)

    # ---- reading ------------------------------------------------------------------

    def last_history_date(self, conn, provider: str, asset_id: str) -> date | None:
        row = conn.execute(
            "SELECT MAX(date) FROM daily_history WHERE provider=? AND asset_id=?", (provider, asset_id)
        ).fetchone()
        return date.fromisoformat(row[0]) if row and row[0] else None

    def latest_run(self, conn):
        return conn.execute("SELECT * FROM ingestion_runs ORDER BY started_at DESC LIMIT 1").fetchone()

    def snapshot_stats(self, conn):
        return conn.execute(
            "SELECT COUNT(DISTINCT asset_id) AS assets, MAX(collected_at) AS newest FROM market_snapshots"
        ).fetchone()

    def history_stats(self, conn):
        return conn.execute(
            "SELECT COUNT(*) AS rows, COUNT(DISTINCT asset_id) AS assets, MIN(date) AS oldest, MAX(date) AS newest "
            "FROM daily_history"
        ).fetchone()

    def latest_snapshots(self, conn, limit: int):
        return conn.execute(
            "SELECT * FROM market_snapshots WHERE collected_at = (SELECT MAX(collected_at) FROM market_snapshots) "
            "ORDER BY market_cap_rank IS NULL, market_cap_rank LIMIT ?",
            (limit,),
        ).fetchall()

    def issue_counts(self, conn, run_id: str) -> dict[str, int]:
        rows = conn.execute(
            "SELECT severity, COUNT(*) AS n FROM data_issues WHERE run_id=? GROUP BY severity", (run_id,)
        ).fetchall()
        return {row["severity"]: row["n"] for row in rows}

    def calls_since(self, conn, provider: str, since: datetime) -> int:
        row = conn.execute(
            "SELECT COALESCE(SUM(api_calls), 0) FROM ingestion_runs WHERE provider=? AND started_at >= ?",
            (provider, to_iso(since)),
        ).fetchone()
        return int(row[0])

    # ---- reading for the screener and the asset report -----------------------------

    def history_stats_by_asset(self, conn) -> dict[str, dict]:
        rows = conn.execute(
            "SELECT asset_id, COUNT(*) AS days, MIN(date) AS first, MAX(date) AS last "
            "FROM daily_history GROUP BY asset_id"
        ).fetchall()
        return {
            r["asset_id"]: {"days": r["days"], "first": date.fromisoformat(r["first"]),
                            "last": date.fromisoformat(r["last"])}
            for r in rows
        }

    def history_series(self, conn, asset_id: str) -> list[tuple[date, float]]:
        rows = conn.execute(
            "SELECT date, price FROM daily_history WHERE asset_id=? ORDER BY date", (asset_id,)
        ).fetchall()
        return [(date.fromisoformat(r["date"]), r["price"]) for r in rows]

    def latest_snapshot_for(self, conn, asset_id: str):
        return conn.execute(
            "SELECT * FROM market_snapshots WHERE asset_id=? ORDER BY collected_at DESC LIMIT 1", (asset_id,)
        ).fetchone()

    def issue_summary(self, conn, asset_id: str) -> list[tuple[str, str, int]]:
        rows = conn.execute(
            "SELECT severity, code, COUNT(*) AS n FROM data_issues WHERE asset_id=? "
            "GROUP BY severity, code ORDER BY n DESC, code",
            (asset_id,),
        ).fetchall()
        return [(r["severity"], r["code"], r["n"]) for r in rows]

    def history_raw_files(self, conn, asset_id: str, limit: int = 5) -> list[tuple[str, str]]:
        rows = conn.execute(
            "SELECT raw_file, MAX(collected_at) AS newest FROM daily_history WHERE asset_id=? "
            "GROUP BY raw_file ORDER BY newest DESC LIMIT ?",
            (asset_id, limit),
        ).fetchall()
        return [(r["raw_file"], r["newest"]) for r in rows]

    def issue_codes(self, conn, run_id: str, limit: int = 10) -> list[tuple[str, str, int]]:
        rows = conn.execute(
            "SELECT severity, code, COUNT(*) AS n FROM data_issues WHERE run_id=? "
            "GROUP BY severity, code ORDER BY n DESC, code LIMIT ?",
            (run_id, limit),
        ).fetchall()
        return [(r["severity"], r["code"], r["n"]) for r in rows]

    def history_rows(self, conn, asset_id: str) -> list[tuple[date, float, float | None]]:
        rows = conn.execute(
            "SELECT date, price, volume FROM daily_history WHERE asset_id=? ORDER BY date", (asset_id,)
        ).fetchall()
        return [(date.fromisoformat(r["date"]), r["price"], r["volume"]) for r in rows]

    def all_history_rows(self, conn) -> dict[str, list[tuple[date, float, float | None]]]:
        grouped: dict[str, list] = {}
        for r in conn.execute("SELECT asset_id, date, price, volume FROM daily_history ORDER BY asset_id, date"):
            grouped.setdefault(r["asset_id"], []).append((date.fromisoformat(r["date"]), r["price"], r["volume"]))
        return grouped

    # ---- token-unlock calendar (typed in by the user) and supply history ------------

    def asset_exists(self, conn, asset_id: str) -> bool:
        return conn.execute("SELECT 1 FROM market_snapshots WHERE asset_id=? LIMIT 1", (asset_id,)).fetchone() is not None

    def add_unlock(self, conn, asset_id: str, unlock_date: date, token_amount: float, source_url: str,
                   note: str | None, entered_at: datetime) -> int:
        cursor = conn.execute(
            "INSERT INTO token_unlocks (asset_id, unlock_date, token_amount, source_url, note, entered_at) "
            "VALUES (?,?,?,?,?,?)",
            (asset_id, unlock_date.isoformat(), token_amount, source_url, note, to_iso(entered_at)),
        )
        conn.commit()
        return int(cursor.lastrowid)

    def list_unlocks(self, conn, asset_id: str | None = None) -> list:
        if asset_id is None:
            return conn.execute("SELECT * FROM token_unlocks ORDER BY unlock_date, id").fetchall()
        return conn.execute("SELECT * FROM token_unlocks WHERE asset_id=? ORDER BY unlock_date, id", (asset_id,)).fetchall()

    def remove_unlock(self, conn, unlock_id: int) -> bool:
        cursor = conn.execute("DELETE FROM token_unlocks WHERE id=?", (unlock_id,))
        conn.commit()
        return cursor.rowcount > 0

    def history_market_caps(self, conn, asset_id: str) -> list[tuple[date, float, float | None]]:
        rows = conn.execute(
            "SELECT date, price, market_cap FROM daily_history WHERE asset_id=? ORDER BY date", (asset_id,)
        ).fetchall()
        return [(date.fromisoformat(r["date"]), r["price"], r["market_cap"]) for r in rows]
