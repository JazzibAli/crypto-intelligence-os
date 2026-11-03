"""Tests for the ingestion pipeline (cio.pipeline), using the mock provider only."""

from __future__ import annotations

import copy
import json
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from cio.pipeline import run_ingest
from cio.providers.base import ProviderAuthError, ProviderError
from cio.providers.mock import MockProvider
from cio.storage import Database
from helpers import IsolatedTestCase

START = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


class Clock:
    def __init__(self, start=START):
        self.now = start

    def __call__(self):
        return self.now

    def advance(self, **kwargs):
        self.now += timedelta(**kwargs)


class RecordingProvider(MockProvider):
    """A mock provider that records requests and can be told to misbehave."""

    def __init__(self, clock, *, fail_for=(), auth_fail_after=None, break_markets=False,
                 tweak_markets=None, crash_on=None):
        super().__init__(clock=clock)
        self.history_calls: list[tuple[str, int]] = []
        self.fail_for = set(fail_for)
        self.auth_fail_after = auth_fail_after
        self.break_markets = break_markets
        self.tweak_markets = tweak_markets
        self.crash_on = crash_on

    def fetch_markets(self, top):
        if self.break_markets:
            raise ProviderError("service unavailable")
        pages = super().fetch_markets(top)
        if self.tweak_markets:
            pages = [replace(p, body=self.tweak_markets(copy.deepcopy(p.body))) for p in pages]
        return pages

    def fetch_history(self, asset_id, days):
        self.history_calls.append((asset_id, days))
        self.calls_made += 1  # pretend each history request is one network call
        if asset_id in self.fail_for:
            raise ProviderError(f"cannot fetch {asset_id}")
        if self.auth_fail_after is not None and len(self.history_calls) > self.auth_fail_after:
            raise ProviderAuthError("the key was rejected")
        if asset_id == self.crash_on:
            raise RuntimeError("a bug")
        return super().fetch_history(asset_id, days)


class PipelineTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.root = self.tmp_path / "data" / "mock"
        self.db = Database(self.root / "cio.sqlite3")

    def ingest(self, provider=None, **options):
        provider = provider or RecordingProvider(self.clock)
        options.setdefault("top", 12)
        options.setdefault("days", 20)
        return provider, run_ingest(provider, self.root, clock=self.clock, **options)

    def scalar(self, sql, *args):
        with self.db.connect() as conn:
            return conn.execute(sql, args).fetchone()[0]

    # ---- a normal run ----
    def test_a_full_run_stores_everything_and_keeps_the_raw_data(self):
        provider, report = self.ingest()
        self.assertEqual(report.status, "ok")
        self.assertEqual((report.snapshots_stored, report.history_ok, report.history_rows_stored), (12, 12, 240))
        self.assertEqual((report.warnings, report.errors, report.history_failed), (0, 0, 0))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM market_snapshots"), 12)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM daily_history"), 240)
        self.assertEqual(self.scalar("SELECT status FROM ingestion_runs"), "ok")
        self.assertEqual(len(list((self.root / "raw").rglob("*.json"))), 13)  # 1 market page + 12 histories

    def test_every_stored_row_traces_back_to_an_existing_raw_file(self):
        self.ingest()
        with self.db.connect() as conn:
            files = {r[0] for r in conn.execute(
                "SELECT raw_file FROM market_snapshots UNION SELECT raw_file FROM daily_history")}
        self.assertEqual(len(files), 13)
        for relative in files:
            envelope = json.loads((self.root / relative).read_text(encoding="utf-8"))
            self.assertTrue(envelope["is_mock"])
            self.assertIn("body", envelope)

    def test_the_stored_raw_body_matches_what_the_provider_returned(self):
        provider, _ = self.ingest(top=3, days=5)
        expected = provider.fetch_history("mock-coin-002", 5).body
        path = next((self.root / "raw").rglob("mock-coin-002.json"))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["body"], expected)

    # ---- re-running ----
    def test_running_again_does_not_duplicate_history(self):
        self.ingest()
        self.clock.advance(hours=1)
        _, report = self.ingest()
        self.assertEqual((report.history_current, report.history_ok, report.history_rows_stored), (12, 0, 0))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM daily_history"), 240)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM market_snapshots"), 24)  # a new snapshot each run
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM ingestion_runs"), 2)

    def test_later_runs_only_ask_for_the_missing_days(self):
        self.ingest()
        self.clock.advance(days=3)
        provider, report = self.ingest()
        self.assertEqual({days for _, days in provider.history_calls}, {5})  # 3 missing days + 2 overlap
        self.assertEqual(report.history_rows_stored, 12 * 5)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM daily_history"), 240 + 12 * 3)
        self.assertEqual(self.scalar("SELECT MAX(date) FROM daily_history"), "2026-11-05")

    def test_two_runs_in_the_same_second_get_different_ids(self):
        _, first = self.ingest(skip_history=True)
        self.clock.advance(milliseconds=1)
        _, second = self.ingest(skip_history=True)
        self.assertNotEqual(first.run_id, second.run_id)
        self.assertTrue(second.run_id.endswith("-mock-2"))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM ingestion_runs"), 2)

    # ---- options ----
    def test_history_can_be_skipped_or_limited(self):
        provider, report = self.ingest(skip_history=True)
        self.assertEqual((report.status, provider.history_calls, report.history_rows_stored), ("ok", [], 0))
        self.clock.advance(hours=1)
        provider, _ = self.ingest(history_top=4)
        self.assertEqual([a for a, _ in provider.history_calls], [f"mock-coin-{i:03d}" for i in range(1, 5)])

    def test_the_call_budget_stops_a_run_cleanly(self):
        provider, report = self.ingest(max_calls=5)
        self.assertEqual((report.status, report.history_ok, report.history_skipped), ("partial", 5, 7))
        self.assertIn("limit of 5", report.note)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM daily_history"), 100)

    # ---- things going wrong ----
    def test_one_failing_asset_does_not_stop_the_others(self):
        _, report = self.ingest(provider=RecordingProvider(self.clock, fail_for={"mock-coin-003"}))
        self.assertEqual((report.status, report.history_ok, report.history_failed), ("partial", 11, 1))
        self.assertEqual(report.failed_assets, ["mock-coin-003"])
        self.assertEqual(report.errors, 1)
        with self.db.connect() as conn:
            row = conn.execute("SELECT asset_id, code, severity FROM data_issues").fetchone()
        self.assertEqual(tuple(row), ("mock-coin-003", "history_fetch_failed", "error"))
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM daily_history WHERE asset_id='mock-coin-003'"), 0)

    def test_a_rejected_key_stops_the_run_and_keeps_earlier_work(self):
        _, report = self.ingest(provider=RecordingProvider(self.clock, auth_fail_after=2))
        self.assertEqual((report.status, report.history_ok, report.history_skipped), ("failed", 2, 10))
        self.assertIn("rejected", report.note)
        self.assertEqual(self.scalar("SELECT COUNT(*) FROM daily_history"), 40)
        self.assertEqual(self.scalar("SELECT status FROM ingestion_runs"), "failed")

    def test_a_failed_market_list_fails_the_run_without_history_calls(self):
        provider, report = self.ingest(provider=RecordingProvider(self.clock, break_markets=True))
        self.assertEqual((report.status, provider.history_calls, report.snapshots_stored), ("failed", [], 0))
        self.assertIn("could not fetch the market list", report.note)
        self.assertEqual(self.scalar("SELECT status FROM ingestion_runs"), "failed")

    def test_an_unexpected_bug_is_recorded_and_then_raised(self):
        with self.assertRaises(RuntimeError):
            self.ingest(provider=RecordingProvider(self.clock, crash_on="mock-coin-002"))
        self.assertEqual(self.scalar("SELECT status FROM ingestion_runs"), "failed")
        self.assertIn("RuntimeError", self.scalar("SELECT note FROM ingestion_runs"))

    # ---- bad data ----
    def test_bad_market_data_is_flagged_never_hidden(self):
        def damage(rows):
            rows.append(copy.deepcopy(rows[0]))  # duplicate id
            rows[1]["current_price"] = -1  # impossible price
            old = START - timedelta(hours=3)
            rows[2]["last_updated"] = old.strftime("%Y-%m-%dT%H:%M:%S.000Z")  # stale
            return rows

        _, report = self.ingest(provider=RecordingProvider(self.clock, tweak_markets=damage), skip_history=True)
        self.assertEqual((report.snapshots_stored, report.warnings, report.stale_assets), (12, 3, 1))
        with self.db.connect() as conn:
            statuses = {r["quality_status"]: r["n"] for r in conn.execute(
                "SELECT quality_status, COUNT(*) AS n FROM market_snapshots GROUP BY quality_status")}
            codes = {r["code"] for r in conn.execute("SELECT code FROM data_issues")}
            price = conn.execute("SELECT price FROM market_snapshots WHERE asset_id='mock-coin-002'").fetchone()[0]
        self.assertEqual(statuses, {"ok": 10, "flagged": 1, "stale": 1})
        self.assertEqual(codes, {"duplicate_id", "out_of_range_current_price", "stale_data"})
        self.assertIsNone(price)  # missing stays missing; no zero, no guess

    def test_getting_fewer_assets_than_requested_is_reported(self):
        _, report = self.ingest(provider=RecordingProvider(self.clock, tweak_markets=lambda rows: rows[:5]),
                                top=10, skip_history=True)
        self.assertEqual(report.snapshots_stored, 5)
        with self.db.connect() as conn:
            codes = {r["code"] for r in conn.execute("SELECT code FROM data_issues")}
        self.assertIn("fewer_assets_than_requested", codes)

    def test_progress_messages_are_sent_to_the_callback(self):
        messages = []
        run_ingest(RecordingProvider(self.clock), self.root, top=12, days=5, clock=self.clock,
                   progress=messages.append)
        self.assertTrue(any("Fetching" in m for m in messages))
        self.assertTrue(any("History 12/12" in m for m in messages))
