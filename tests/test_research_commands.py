"""Tests for `cio screen` and `cio report` on the command line."""

from __future__ import annotations

import argparse
import unittest
from pathlib import Path
from unittest import mock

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


class DashboardCommand(IsolatedTestCase):
    def test_dashboard_is_written_and_the_path_is_shown(self):
        run_main("ingest", "--top", "6", "--days", "200")
        code, out, _ = run_main("dashboard", "--asset-pages", "2")
        self.assertEqual(code, 0)
        self.assertIn("Dashboard written: 3 page(s)", out)
        self.assertIn("index.html", out)
        index = Path("data", "mock", "dashboard", "index.html")
        self.assertIn("MOCK DATA", index.read_text(encoding="utf-8"))
        self.assertEqual(len(list(Path("data", "mock", "dashboard", "assets").glob("*.html"))), 2)

    def test_dashboard_can_open_the_browser(self):
        run_main("ingest", "--top", "3", "--days", "10")
        with mock.patch("cio.main.webbrowser.open") as opener:
            code, _, _ = run_main("dashboard", "--open")
        self.assertEqual(code, 0)
        (url,) = opener.call_args.args
        self.assertTrue(url.startswith("file://") and url.endswith("/dashboard/index.html"))

    def test_dashboard_before_any_data_still_works(self):
        code, _, _ = run_main("dashboard")
        self.assertEqual(code, 0)
        self.assertIn("No data yet", Path("data", "mock", "dashboard", "index.html").read_text(encoding="utf-8"))

    def test_thresholds_apply_to_the_dashboard_too(self):
        run_main("ingest", "--top", "12", "--days", "200")
        run_main("dashboard", "--min-market-cap", "100B")
        self.assertIn("$100.00B", Path("data", "mock", "dashboard", "index.html").read_text(encoding="utf-8"))

    def test_bad_options_are_rejected(self):
        for args in (("dashboard", "--asset-pages", "0"), ("dashboard", "--min-volume", "lots")):
            with self.subTest(args=args):
                self.assertEqual(run_main(*args)[0], 2)


class IndicatorsCommand(IsolatedTestCase):
    def test_indicators_are_printed_with_the_mock_banner(self):
        run_main("ingest", "--top", "3", "--days", "250")
        code, out, _ = run_main("indicators", "mock-coin-001")
        self.assertEqual(code, 0)
        self.assertIn("MOCK DATA", out)
        self.assertIn("Technical indicators for mock-coin-001", out)
        self.assertIn("200-day average", out)
        self.assertIn("RSI (14 days)", out)
        self.assertIn("They are not signals", out)

    def test_errors_are_clear(self):
        code, _, err = run_main("indicators", "mock-coin-001")
        self.assertEqual((code, "no data yet" in err), (1, True))
        run_main("ingest", "--top", "3", "--days", "30")
        code, _, err = run_main("indicators", "bitcoin")
        self.assertEqual(code, 1)
        self.assertIn("no daily history for 'bitcoin'", err)
