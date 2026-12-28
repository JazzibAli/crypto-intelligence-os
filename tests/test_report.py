"""Tests for the asset research report (cio.report)."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

from cio.core.exceptions import DataNotFoundError
from cio.pipeline import run_ingest
from cio.records import DailyPoint, Issue, MarketSnapshot
from cio.report import build_asset_report
from cio.screener import ScreenConfig
from cio.storage import Database
from helpers import IsolatedTestCase
from test_pipeline import Clock, RecordingProvider

NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
FIRST_DAY = date(2026, 8, 1)


class ReportOnMockData(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        clock = Clock()
        self.root = self.tmp_path / "data" / "mock"
        self.db = Database(self.root / "cio.sqlite3")
        run_ingest(RecordingProvider(clock), self.root, top=5, days=200, clock=clock)

    def report(self, asset="mock-coin-002", **config):
        return build_asset_report(self.db, asset, ScreenConfig(**config), "mock", NOW)

    def test_all_twenty_sections_appear_in_order(self):
        numbers = [int(n) for n in re.findall(r"^## (\d+)\. ", self.report(), flags=re.M)]
        self.assertEqual(numbers, list(range(1, 21)))

    def test_mock_data_is_labelled_and_the_report_is_not_advice(self):
        text = self.report()
        self.assertIn("MOCK DATA", text)
        self.assertIn("not investment advice", text)
        self.assertIn("made-up sample data", text)

    def test_sections_without_data_say_so_instead_of_inventing_content(self):
        text = self.report()
        self.assertGreaterEqual(text.count("Not available yet"), 7)
        self.assertIn("NOT evidence of safety", text)
        self.assertIn("No forecasts are made", text)
        self.assertIn("No score is given", text)

    def test_unknown_asset_gives_a_helpful_error(self):
        with self.assertRaisesRegex(DataNotFoundError, "no data for 'bitcoin'"):
            self.report("bitcoin")

    def test_next_action_names_the_missing_checks(self):
        text = self.report()
        self.assertIn("Checks that could not be made", text)
        self.assertIn("verified and audited", text)
        self.assertIn("Doing nothing is always a valid outcome", text)

    def test_a_rejected_asset_explains_why(self):
        text = self.report("mock-coin-005", min_market_cap=1e12)
        self.assertIn("Stop here unless you change the thresholds", text)
        self.assertIn("below the minimum", text)

    def test_evidence_points_to_the_raw_files(self):
        text = self.report()
        self.assertRegex(text, r"raw file `raw/mock/markets/[^`]+page-1\.json`")
        self.assertRegex(text, r"History raw file: `raw/mock/history/[^`]+mock-coin-002\.json`")


def seed(db, prices, *, snapshot_changes=None, provider="coingecko", is_mock=False, first_day=FIRST_DAY):
    """Put one asset with known daily prices into an empty database."""
    values = dict(provider=provider, asset_id="alpha", collected_at=NOW, symbol="alp", name="Alpha", currency="usd",
                  price=prices[-1] if prices else 1.0, market_cap=2_000_000_000.0, volume_24h=100_000_000.0,
                  market_cap_rank=3, fully_diluted_valuation=None, circulating_supply=None, total_supply=None,
                  max_supply=None, event_time=NOW - timedelta(minutes=1), quality_status="ok", is_mock=is_mock)
    values.update(snapshot_changes or {})
    with db.connect() as conn:
        db.start_run(conn, "run1", provider, is_mock, NOW, 1)
        db.add_snapshots(conn, [(MarketSnapshot(**values), "raw/x/markets/run1/page-1.json")], "run1")
        points = []
        for i, price in enumerate(prices):
            day = first_day + timedelta(days=i)
            observed = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
            points.append(DailyPoint(provider, "alpha", day, observed, "usd", price, 1e9, 1e6, NOW, "ok", is_mock))
        if points:
            db.add_history(conn, points, "run1", "raw/x/history/run1/alpha.json")


class ReportCalculations(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.db = Database(self.tmp_path / "data" / "live" / "cio.sqlite3")

    def report(self, **config):
        return build_asset_report(self.db, "alpha", ScreenConfig(**config), "live", NOW)

    def test_returns_volatility_and_extremes_match_hand_calculations(self):
        seed(self.db, [100.0 + i for i in range(91)])  # a steady rise from 100 to 190
        text = self.report()
        self.assertIn("30 days: +18.8%", text)  # 190 / 160 - 1
        self.assertIn("90 days: +90.0%", text)  # 190 / 100 - 1
        self.assertIn("180 days: n/a", text)  # not enough history, and no guessing
        self.assertIn("365 days: n/a", text)
        self.assertIn("Largest fall from a peak: none", text)
        self.assertIn("from 90 daily returns", text)
        self.assertIn("Best day: +1.0% on 2026-08-02", text)  # 101 / 100 - 1
        self.assertIn("91 daily points, 2026-08-01 to 2026-10-30, 0 missing day(s)", text)

    def test_largest_fall_is_reported_with_its_dates(self):
        seed(self.db, [100.0, 120.0, 90.0, 110.0, 80.0])
        text = self.report(min_history_days=1)
        self.assertIn("Largest fall from a peak: -33.3% (peak 2026-08-02, low 2026-08-05)", text)
        self.assertIn("Volatility: n/a (needs at least 20 daily returns; have 4)", text)

    def test_missing_days_are_counted(self):
        seed(self.db, [100.0, 101.0, 102.0])
        with self.db.connect() as conn:
            conn.execute("DELETE FROM daily_history WHERE date='2026-08-02'")
        self.assertIn("1 missing day(s)", self.report(min_history_days=1))

    def test_tokenomics_ratios(self):
        seed(self.db, [100.0] * 3, snapshot_changes=dict(
            circulating_supply=500.0, total_supply=1000.0, max_supply=2000.0, fully_diluted_valuation=4_000_000_000.0))
        text = self.report(min_history_days=1)
        self.assertIn("Circulating / total supply: 50.0%", text)
        self.assertIn("Circulating / maximum supply: 25.0%", text)
        self.assertIn("FDV is 2.00x the market cap", text)

    def test_missing_values_show_as_not_available_never_as_zero(self):
        seed(self.db, [100.0] * 3, snapshot_changes=dict(market_cap=None, volume_24h=None))
        text = self.report(min_history_days=1)
        self.assertIn("- Market cap: n/a", text)
        self.assertIn("- 24-hour trading volume: n/a", text)
        self.assertIn("the provider gave no value", text)

    def test_no_history_says_how_to_get_it(self):
        seed(self.db, [])
        text = self.report()
        self.assertIn("no daily history has been collected", text)
        self.assertIn("Run `cio ingest`", text)

    def test_recorded_data_problems_are_listed(self):
        seed(self.db, [100.0] * 3)
        with self.db.connect() as conn:
            self.db.add_issues(conn, "run1", "coingecko", "markets",
                               [Issue("warning", "market_cap_mismatch", "x", "alpha")] * 2, None, NOW)
        text = self.report(min_history_days=1)
        self.assertIn("warning: `market_cap_mismatch` x 2", text)

    def test_live_reports_carry_the_provider_attribution(self):
        seed(self.db, [100.0] * 3)
        text = self.report(min_history_days=1)
        self.assertIn("Data provided by CoinGecko", text)
        self.assertNotIn("MOCK DATA", text)
        self.assertIn("Provider: coingecko", text)


class ReportTechnicalSection(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.db = Database(self.tmp_path / "data" / "live" / "cio.sqlite3")

    def report(self, **config):
        return build_asset_report(self.db, "alpha", ScreenConfig(**config), "live", NOW)

    def test_indicator_readings_match_hand_calculations(self):
        seed(self.db, [100.0 + i for i in range(60)])  # 100 .. 159
        text = self.report(min_history_days=1)
        self.assertIn("## 4. Technical analysis", text)
        self.assertIn("latest unbroken stretch of 60 daily points", text)
        self.assertIn("20-day average $149.50: the price is 6.4% above it", text)
        self.assertIn("RSI (14 days): 100.0", text)
        self.assertIn("Not available with this data: average true range", text)
        self.assertNotIn("_Not available yet. Needs: indicators", text)

    def test_too_little_history_says_so(self):
        seed(self.db, [100.0 + i for i in range(10)])
        text = self.report(min_history_days=1)
        self.assertIn("indicators need at least 20 unbroken daily points; this asset has 10", text)

    def test_a_gap_shortens_the_window_and_the_report_says_so(self):
        seed(self.db, [100.0 + i for i in range(60)])
        with self.db.connect() as conn:
            conn.execute("DELETE FROM daily_history WHERE date='2026-08-11'")  # day 10 of 60
        self.assertIn("latest unbroken stretch of 49 daily points", self.report(min_history_days=1))


class ReportTokenomicsSection(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.db = Database(self.tmp_path / "data" / "live" / "cio.sqlite3")

    def report(self):
        return build_asset_report(self.db, "alpha", ScreenConfig(min_history_days=1), "live", NOW)

    def test_unlocks_you_entered_appear_with_their_source_and_status(self):
        seed(self.db, [100.0] * 5, snapshot_changes=dict(circulating_supply=1_000_000.0, price=100.0, market_cap=1e8, volume_24h=1e7))
        with self.db.connect() as conn:
            self.db.add_unlock(conn, "alpha", NOW.date() + timedelta(days=40), 250_000.0, "https://example.test/vesting", None, NOW)
        text = self.report()
        self.assertIn("250,000 tokens, 25.0% of circulating supply", text)
        self.assertIn("Source: https://example.test/vesting", text)
        self.assertIn("user-entered, unverified", text)

    def test_no_unlocks_says_that_is_not_evidence(self):
        seed(self.db, [100.0] * 5)
        self.assertIn("That is NOT evidence that none exist", self.report())

    def test_supply_growth_is_labelled_implied(self):
        seed(self.db, [100.0] * 5)
        text = self.report()
        self.assertIn("implied from the stored history", text)
        self.assertIn("implied, not reported", text)
