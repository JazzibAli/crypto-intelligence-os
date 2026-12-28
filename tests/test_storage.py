"""Tests for the raw archive and the SQLite database (cio.storage)."""

from __future__ import annotations

import json
import sqlite3
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from cio.records import DailyPoint, Issue, MarketSnapshot, RawResponse
from cio.storage import SCHEMA_VERSION, Database, RawArchive, StorageError
from helpers import IsolatedTestCase

NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


def make_raw(name="page-1", body=None, kind="markets"):
    return RawResponse("coingecko", kind, name, "https://example.test/coins/markets", {"page": 1}, NOW, 200,
                       [{"id": "a", "n": [1, 2.5, None]}] if body is None else body, False)


def snapshot(asset_id="alpha", rank=1, at=NOW, **changes):
    values = dict(provider="coingecko", asset_id=asset_id, collected_at=at, symbol="a", name="A", currency="usd",
                  price=1.5, market_cap=100.0, volume_24h=10.0, market_cap_rank=rank,
                  fully_diluted_valuation=None, circulating_supply=None, total_supply=None, max_supply=None,
                  event_time=at, quality_status="ok", is_mock=False)
    values.update(changes)
    return MarketSnapshot(**values)


def point(day=date(2026, 11, 1), price=10.0, asset_id="alpha"):
    observed = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    return DailyPoint("coingecko", asset_id, day, observed, "usd", price, 1000.0, 50.0, NOW, "ok", False)


class RawArchiveTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.archive = RawArchive(self.tmp_path / "raw")

    def test_saves_the_response_with_its_body_unchanged(self):
        raw = make_raw()
        path = self.archive.save("run1", raw)
        self.assertEqual(path, self.tmp_path / "raw" / "coingecko" / "markets" / "run1" / "page-1.json")
        saved = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(saved["body"], raw.body)
        self.assertEqual(saved["provider"], "coingecko")
        self.assertEqual(saved["fetched_at"], "2026-11-02T12:00:00.000Z")
        self.assertEqual(saved["request"]["params"], {"page": 1})
        self.assertEqual(saved["http_status"], 200)
        self.assertFalse(saved["is_mock"])

    def test_never_overwrites_an_existing_file(self):
        path = self.archive.save("run1", make_raw(body=[{"id": "first"}]))
        with self.assertRaises(StorageError):
            self.archive.save("run1", make_raw(body=[{"id": "second"}]))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["body"], [{"id": "first"}])

    def test_unsafe_names_stay_inside_the_archive(self):
        path = self.archive.save("run1", make_raw(name="../../evil"))
        self.assertTrue(path.resolve().is_relative_to((self.tmp_path / "raw").resolve()))

    def test_names_that_clean_to_the_same_text_do_not_collide(self):
        first = self.archive.save("run1", make_raw(name="a/b"))
        second = self.archive.save("run1", make_raw(name="a:b"))
        self.assertNotEqual(first, second)


class DatabaseTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.db = Database(self.tmp_path / "db" / "cio.sqlite3")

    def start_run(self, conn, run_id="run1"):
        self.db.start_run(conn, run_id, "coingecko", False, NOW, 10)

    def test_creates_the_schema_once(self):
        with self.db.connect() as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertTrue({"ingestion_runs", "market_snapshots", "daily_history", "data_issues"} <= tables)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.start_run(conn)
        with self.db.connect() as conn:  # reopening keeps the data
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0], 1)

    def test_a_version_1_database_is_upgraded_without_losing_data(self):
        with self.db.connect() as conn:
            self.start_run(conn)
            conn.execute("DROP TABLE token_unlocks")  # what a version 1 database looked like
            conn.execute("PRAGMA user_version = 1")
        with self.db.connect() as conn:  # opening upgrades it
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM token_unlocks").fetchone()[0], 0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0], 1)

    def test_unlock_calendar_entries(self):
        with self.db.connect() as conn:
            self.assertFalse(self.db.asset_exists(conn, "alpha"))
            self.start_run(conn)
            self.db.add_snapshots(conn, [(snapshot("alpha"), "raw/a.json")], "run1")
            self.assertTrue(self.db.asset_exists(conn, "alpha"))
            later = self.db.add_unlock(conn, "alpha", date(2027, 3, 1), 2_000_000.0, "https://example.test/b", None, NOW)
            sooner = self.db.add_unlock(conn, "alpha", date(2027, 1, 1), 1_000_000.0, "https://example.test/a", "team", NOW)
            self.db.add_unlock(conn, "beta", date(2027, 2, 1), 5.0, "https://example.test/c", None, NOW)
            rows = self.db.list_unlocks(conn, "alpha")
            self.assertEqual([r["id"] for r in rows], [sooner, later])  # by date, not by entry order
            self.assertEqual(rows[0]["status"], "user-entered, unverified")
            self.assertEqual(len(self.db.list_unlocks(conn)), 3)
            self.assertTrue(self.db.remove_unlock(conn, sooner))
            self.assertFalse(self.db.remove_unlock(conn, sooner))

    def test_an_unlock_must_have_a_positive_amount(self):
        with self.db.connect() as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.add_unlock(conn, "alpha", date(2027, 1, 1), 0.0, "https://example.test/a", None, NOW)

    def test_refuses_a_database_from_a_newer_version(self):
        self.db.path.parent.mkdir(parents=True)
        raw_conn = sqlite3.connect(self.db.path)
        raw_conn.execute("PRAGMA user_version = 99")
        raw_conn.close()
        with self.assertRaises(StorageError):
            self.db.open()

    def test_a_date_already_stored_is_replaced_not_duplicated(self):
        with self.db.connect() as conn:
            self.start_run(conn)
            self.start_run(conn, "run2")
            self.db.add_history(conn, [point(price=10.0)], "run1", "raw/a.json")
            self.db.add_history(conn, [point(price=11.0)], "run2", "raw/b.json")
            rows = conn.execute("SELECT price, run_id, raw_file FROM daily_history").fetchall()
        self.assertEqual([tuple(r) for r in rows], [(11.0, "run2", "raw/b.json")])

    def test_last_history_date(self):
        with self.db.connect() as conn:
            self.start_run(conn)
            self.assertIsNone(self.db.last_history_date(conn, "coingecko", "alpha"))
            self.db.add_history(conn, [point(date(2026, 10, 30)), point(date(2026, 11, 1))], "run1", "raw/a.json")
            self.assertEqual(self.db.last_history_date(conn, "coingecko", "alpha"), date(2026, 11, 1))
            self.assertIsNone(self.db.last_history_date(conn, "coingecko", "beta"))

    def test_only_warnings_and_errors_are_stored_as_issues(self):
        issues = [Issue("info", "note", "fyi"), Issue("warning", "w", "careful", "alpha"), Issue("error", "e", "bad")]
        with self.db.connect() as conn:
            self.start_run(conn)
            stored = self.db.add_issues(conn, "run1", "coingecko", "markets", issues, "raw/a.json", NOW)
            self.assertEqual(stored, 2)
            self.assertEqual(self.db.issue_counts(conn, "run1"), {"warning": 1, "error": 1})

    def test_every_row_must_belong_to_a_known_run(self):
        with self.db.connect() as conn:
            with self.assertRaises(sqlite3.IntegrityError):
                self.db.add_snapshots(conn, [(snapshot(), "raw/a.json")], "no-such-run")

    def test_latest_snapshots_returns_only_the_newest_in_rank_order(self):
        later = NOW + timedelta(hours=1)
        with self.db.connect() as conn:
            self.start_run(conn)
            self.db.add_snapshots(conn, [(snapshot("old", 1, NOW), "raw/a.json")], "run1")
            self.db.add_snapshots(conn, [
                (snapshot("c", None, later), "raw/b.json"),
                (snapshot("b", 2, later), "raw/b.json"),
                (snapshot("a", 1, later), "raw/b.json"),
            ], "run1")
            rows = self.db.latest_snapshots(conn, 10)
        self.assertEqual([r["asset_id"] for r in rows], ["a", "b", "c"])

    def test_counts_api_calls_since_a_date(self):
        with self.db.connect() as conn:
            self.db.start_run(conn, "old", "coingecko", False, NOW - timedelta(days=40), 1)
            self.db.finish_run(conn, "old", finished_at=NOW, status="ok", api_calls=7, snapshots=0, history_rows=0,
                               history_ok=0, history_failed=0, history_current=0, history_skipped=0, note=None)
            self.start_run(conn)
            self.db.finish_run(conn, "run1", finished_at=NOW, status="ok", api_calls=5, snapshots=0, history_rows=0,
                               history_ok=0, history_failed=0, history_current=0, history_skipped=0, note=None)
            self.assertEqual(self.db.calls_since(conn, "coingecko", NOW - timedelta(days=1)), 5)
            self.assertEqual(self.db.calls_since(conn, "coingecko", NOW - timedelta(days=60)), 12)

    def test_an_error_inside_connect_rolls_back(self):
        with self.assertRaises(RuntimeError):
            with self.db.connect() as conn:
                conn.execute("INSERT INTO ingestion_runs (run_id, provider, is_mock, started_at, status) "
                             "VALUES ('x', 'p', 0, 't', 's')")
                raise RuntimeError("boom")
        with self.db.connect() as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM ingestion_runs").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
