"""Tests for the screener (cio.screener)."""

from __future__ import annotations

import copy
import unittest
from datetime import timedelta

from cio.pipeline import run_ingest
from cio.screener import (
    ELIGIBLE, FAIL, FURTHER, PASS, REJECT, UNCHECKED, UNKNOWN, CriterionResult, ScreenConfig, decide,
    screen_assets,
)
from cio.storage import Database
from helpers import IsolatedTestCase
from test_pipeline import START, Clock, RecordingProvider


class Decide(unittest.TestCase):
    def results(self, *statuses):
        return [CriterionResult(f"k{i}", f"Check {i}", s, "") for i, s in enumerate(statuses)]

    def test_everything_passing_is_eligible_for_consideration_only(self):
        self.assertEqual(decide(self.results(PASS, PASS)), ELIGIBLE)

    def test_something_unchecked_means_further_research(self):
        self.assertEqual(decide(self.results(PASS, UNKNOWN)), FURTHER)

    def test_one_failure_rejects_no_matter_how_much_else_passes(self):
        self.assertEqual(decide(self.results(PASS, PASS, PASS, FAIL)), REJECT)
        self.assertEqual(decide(self.results(UNKNOWN, FAIL)), REJECT)


class Config(unittest.TestCase):
    def test_invalid_thresholds_are_refused(self):
        for bad in ({"min_market_cap": -1}, {"min_volume_24h": -5}, {"min_history_days": 0}):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    ScreenConfig(**bad)


class ScreenerTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.root = self.tmp_path / "data" / "mock"
        self.db = Database(self.root / "cio.sqlite3")

    def ingest(self, *, top=12, days=200, skip_history=False, **provider_options):
        provider = RecordingProvider(self.clock, **provider_options)
        return run_ingest(provider, self.root, top=top, days=days, clock=self.clock, skip_history=skip_history)

    def screen(self, **config):
        return {r.asset_id: r for r in screen_assets(self.db, ScreenConfig(**config))}

    def criterion(self, result, key):
        return next(c for c in result.criteria if c.key == key)

    def test_nothing_is_screened_before_any_data_exists(self):
        self.assertEqual(screen_assets(self.db, ScreenConfig()), [])

    def test_with_default_sources_nothing_can_be_eligible(self):
        self.ingest()
        results = screen_assets(self.db, ScreenConfig())
        self.assertEqual(len(results), 12)
        self.assertEqual([r.market_cap_rank for r in results], list(range(1, 13)))
        for result in results:
            self.assertEqual(result.outcome, FURTHER)
            self.assertEqual(len(result.with_status(UNKNOWN)), len(UNCHECKED))  # the gaps are always shown
            self.assertEqual(len(result.with_status(PASS)), 4)

    def test_market_cap_threshold(self):
        self.ingest()
        results = self.screen(min_market_cap=1e11)
        self.assertEqual({a for a, r in results.items() if r.outcome == FURTHER},
                         {"mock-coin-001", "mock-coin-002", "mock-coin-003"})
        rejected = results["mock-coin-004"]
        self.assertEqual(rejected.outcome, REJECT)
        check = self.criterion(rejected, "market_cap")
        self.assertEqual(check.status, FAIL)
        self.assertIn("below the minimum", check.reason)

    def test_volume_threshold(self):
        self.ingest()
        results = self.screen(min_volume_24h=1e15)
        self.assertTrue(all(r.outcome == REJECT for r in results.values()))
        self.assertTrue(all(self.criterion(r, "volume_24h").status == FAIL for r in results.values()))

    def test_short_history_fails_and_enough_history_passes(self):
        self.ingest(days=30)
        self.assertTrue(all(r.outcome == REJECT for r in self.screen(min_history_days=60).values()))
        self.assertTrue(all(r.outcome == FURTHER for r in self.screen(min_history_days=10).values()))

    def test_missing_history_is_unknown_not_a_failure(self):
        self.ingest(skip_history=True)
        result = self.screen()["mock-coin-001"]
        self.assertEqual(self.criterion(result, "history_days").status, UNKNOWN)
        self.assertEqual(result.outcome, FURTHER)

    def test_a_missing_market_cap_is_unknown_never_a_pass(self):
        def remove_cap(rows):
            rows[0]["market_cap"] = None
            return rows

        self.ingest(tweak_markets=remove_cap)
        result = self.screen()["mock-coin-001"]
        check = self.criterion(result, "market_cap")
        self.assertEqual(check.status, UNKNOWN)
        self.assertEqual(check.reason, "the provider gave no value")
        self.assertNotEqual(result.outcome, ELIGIBLE)

    def test_a_missing_price_is_a_data_integrity_failure(self):
        def remove_price(rows):
            rows[0]["current_price"] = None
            return rows

        self.ingest(tweak_markets=remove_price)
        result = self.screen()["mock-coin-001"]
        self.assertEqual(self.criterion(result, "data_integrity").status, FAIL)
        self.assertEqual(result.outcome, REJECT)

    def test_stale_provider_data_is_rejected(self):
        def make_stale(rows):
            rows[0]["last_updated"] = (START - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
            return rows

        self.ingest(tweak_markets=make_stale)
        result = self.screen()["mock-coin-001"]
        self.assertIn("stale", self.criterion(result, "data_integrity").reason)
        self.assertEqual(result.outcome, REJECT)

    def test_an_unreadable_update_time_leaves_integrity_unknown(self):
        def break_time(rows):
            rows[0]["last_updated"] = "yesterday"
            return rows

        self.ingest(tweak_markets=break_time)
        result = self.screen()["mock-coin-001"]
        self.assertEqual(self.criterion(result, "data_integrity").status, UNKNOWN)
        self.assertEqual(result.outcome, FURTHER)

    def test_minor_warnings_do_not_reject_but_are_mentioned(self):
        def mismatch(rows):
            rows[0]["circulating_supply"] = rows[0]["circulating_supply"] * 3  # market cap no longer matches
            return rows

        self.ingest(tweak_markets=mismatch)
        result = self.screen()["mock-coin-001"]
        check = self.criterion(result, "data_integrity")
        self.assertEqual(check.status, PASS)
        self.assertIn("minor data warnings", check.reason)


if __name__ == "__main__":
    unittest.main()
