"""Tests for the text reports (cio.reporting)."""

from __future__ import annotations

from datetime import timedelta

from cio.pipeline import run_ingest
from cio.reporting import format_report, format_status, format_top
from cio.storage import Database
from helpers import IsolatedTestCase
from test_pipeline import START, Clock, RecordingProvider


class ReportingTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.root = self.tmp_path / "data" / "mock"
        self.db = Database(self.root / "cio.sqlite3")

    def ingest(self, **options):
        options.setdefault("top", 12)
        options.setdefault("days", 20)
        return run_ingest(RecordingProvider(self.clock), self.root, clock=self.clock, **options)

    def test_status_without_data_says_so(self):
        text = format_status(self.db, "mock", START)
        self.assertIn("No data yet", text)
        self.assertIn("MOCK DATA", text)

    def test_status_after_a_run_shows_fresh_data(self):
        self.ingest()
        text = format_status(self.db, "mock", START + timedelta(minutes=5))
        self.assertIn("12 assets", text)
        self.assertIn("240 rows", text)
        self.assertEqual(text.count("[FRESH]"), 2)
        self.assertNotIn("STALE", text)
        self.assertIn("status: ok", text)

    def test_status_warns_when_data_gets_old(self):
        self.ingest()
        text = format_status(self.db, "mock", START + timedelta(days=4))
        self.assertEqual(text.count("[STALE]"), 2)

    def test_status_shows_the_call_count_only_for_live_data(self):
        self.ingest()
        self.assertNotIn("API calls", format_status(self.db, "mock", START))
        with self.db.connect() as conn:
            conn.execute("UPDATE ingestion_runs SET is_mock=0, provider='coingecko', api_calls=42")
        text = format_status(self.db, "live", START)
        self.assertIn("42 of 10,000", text)
        self.assertIn("Data provided by CoinGecko", text)
        self.assertNotIn("MOCK DATA", text)

    def test_top_lists_the_newest_snapshot_in_rank_order(self):
        self.ingest()
        text = format_top(self.db, "mock", 3, START)
        rows = [line for line in text.splitlines() if "mock-coin-" in line]
        self.assertEqual(len(rows), 3)
        self.assertIn("mock-coin-001", rows[0])
        self.assertIn("MOCK DATA", text)
        self.assertIn("provider-reported", text)

    def test_top_without_data_says_so(self):
        self.assertIn("No data yet", format_top(self.db, "mock", 5, START))

    def test_run_report_summarises_a_failure_clearly(self):
        provider = RecordingProvider(self.clock, fail_for={"mock-coin-002"})
        report = run_ingest(provider, self.root, top=4, days=5, clock=self.clock)
        text = format_report(report)
        self.assertIn("PARTIAL", text)
        self.assertIn("mock-coin-002", text)
        self.assertIn("1 failed", text)
        self.assertIn("MOCK", text)
