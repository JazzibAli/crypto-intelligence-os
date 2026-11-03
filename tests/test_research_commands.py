"""Tests for `cio screen` and `cio report` on the command line."""

from __future__ import annotations

import argparse
import unittest
from pathlib import Path

from cio.main import _amount
from helpers import IsolatedTestCase, run_main


class AmountParser(unittest.TestCase):
    def test_understands_suffixes(self):
        self.assertEqual(_amount("50M"), 50e6)
        self.assertEqual(_amount("1.5B"), 1.5e9)
        self.assertEqual(_amount("250k"), 250e3)
        self.assertEqual(_amount("123"), 123.0)
        self.assertEqual(_amount(" 2m "), 2e6)

    def test_rejects_things_that_are_not_amounts(self):
        for bad in ("lots", "-5", "5X", "", "1e6"):
            with self.subTest(bad=bad):
                with self.assertRaises(argparse.ArgumentTypeError):
                    _amount(bad)


class ScreenAndReportCommands(IsolatedTestCase):
    def ingest(self, top="12", days="200"):
        code, _, _ = run_main("ingest", "--top", top, "--days", days)
        self.assertEqual(code, 0)

    def test_screen_before_any_data_is_friendly(self):
        code, out, _ = run_main("screen")
        self.assertEqual(code, 0)
        self.assertIn("No market snapshot to screen yet", out)

    def test_screen_shows_outcomes_thresholds_and_the_gaps(self):
        self.ingest()
        code, out, _ = run_main("screen")
        self.assertEqual(code, 0)
        self.assertIn("MOCK DATA", out)
        self.assertIn("NOT investment rules", out)
        self.assertIn("Not checked yet (no data source)", out)
        self.assertIn("reject 0 | further research required 12 | eligible for human consideration 0", out)

    def test_thresholds_can_be_changed_with_friendly_amounts(self):
        self.ingest()
        _, out, _ = run_main("screen", "--min-market-cap", "100B")
        self.assertIn("reject 9 | further research required 3", out)
        self.assertIn("market cap >= $100.00B", out)

    def test_limit_and_outcome_filters(self):
        self.ingest()
        _, out, _ = run_main("screen", "--limit", "2")
        self.assertIn("and 10 more", out)
        _, out, _ = run_main("screen", "--outcome", "reject")
        self.assertIn("(no assets with that outcome)", out)

    def test_bad_screen_options_are_rejected(self):
        for args in (("screen", "--min-market-cap", "lots"), ("screen", "--outcome", "buy"),
                     ("screen", "--min-history-days", "0"), ("screen", "--limit", "0")):
            with self.subTest(args=args):
                self.assertEqual(run_main(*args)[0], 2)

    def test_report_prints_and_can_be_saved(self):
        self.ingest()
        code, out, _ = run_main("report", "mock-coin-001", "--save")
        self.assertEqual(code, 0)
        self.assertIn("## 12. Historical performance", out)
        self.assertIn("Saved:", out)
        saved = list(Path("data", "mock", "reports").glob("mock-coin-001_*.md"))
        self.assertEqual(len(saved), 1)
        self.assertIn("## 20. Evidence and source references", saved[0].read_text(encoding="utf-8"))

    def test_report_for_an_unknown_asset_or_without_data_is_a_clear_error(self):
        code, _, err = run_main("report", "mock-coin-001")
        self.assertEqual(code, 1)
        self.assertIn("no data yet", err)
        self.ingest()
        code, _, err = run_main("report", "bitcoin")
        self.assertEqual(code, 1)
        self.assertIn("no data for 'bitcoin'", err)
