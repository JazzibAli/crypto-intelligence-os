"""Tests for technical analysis and market breadth (cio.technical)."""

from __future__ import annotations

import unittest
from datetime import date, datetime, timedelta, timezone

from cio import technical
from cio.records import DailyPoint
from cio.storage import Database
from helpers import IsolatedTestCase

D0 = date(2026, 1, 1)
NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)


def rows(prices, volumes=None, start=D0):
    return [(start + timedelta(days=i), p, None if volumes is None else volumes[i]) for i, p in enumerate(prices)]


class Stretch(unittest.TestCase):
    def test_the_latest_unbroken_run_is_used(self):
        data = rows([1, 2, 3, 4, 5])
        del data[2]  # one missing day
        stretch = technical.latest_stretch(data)
        self.assertEqual([r[1] for r in stretch], [4, 5])

    def test_edge_cases(self):
        self.assertEqual(technical.latest_stretch([]), [])
        self.assertEqual(len(technical.latest_stretch(rows([1, 2, 3]))), 3)


class Analyze(unittest.TestCase):
    def test_too_little_history_calculates_nothing(self):
        summary = technical.analyze(rows([100.0] * 19))
        self.assertEqual(summary.stretch_days, 19)
        self.assertIsNone(summary.sma)
        self.assertIn("this asset has 19", technical.describe(summary)[0])

    def test_a_steady_rise_matches_hand_calculations(self):
        summary = technical.analyze(rows([100.0 + i for i in range(60)]))  # 100 .. 159
        self.assertEqual((summary.stretch_days, summary.last_price), (60, 159.0))
        self.assertAlmostEqual(summary.sma[20], sum(range(140, 160)) / 20)  # 149.5
        self.assertAlmostEqual(summary.sma[50], sum(range(110, 160)) / 50)  # 134.5
        self.assertIsNone(summary.sma[200])  # not enough days, and not guessed
        self.assertEqual(summary.rsi14, 100.0)  # only gains
        self.assertGreater(summary.macd[0], 0)
        self.assertIsNone(summary.range90)  # needs 90 days
        self.assertEqual(summary.range_all, (100.0, 159.0, 1.0, 60))

    def test_missing_days_cut_the_window_instead_of_being_bridged(self):
        data = rows([100.0 + i for i in range(100)])
        del data[30]
        summary = technical.analyze(data)
        self.assertEqual(summary.stretch_days, 69)  # only the days after the gap
        self.assertEqual(summary.stretch_start, D0 + timedelta(days=31))

    def test_volume_ratio_uses_the_last_thirty_days(self):
        volumes = [10.0] * 59 + [40.0]
        summary = technical.analyze(rows([100.0 + i for i in range(60)], volumes))
        self.assertAlmostEqual(summary.volume_ratio30, 40.0 / ((29 * 10.0 + 40.0) / 30))
        self.assertEqual(summary.volume_latest, 40.0)

    def test_missing_volume_means_no_ratio(self):
        volumes = [10.0] * 60
        volumes[45] = None
        self.assertIsNone(technical.analyze(rows([100.0 + i for i in range(60)], volumes)).volume_ratio30)
        self.assertIsNone(technical.analyze(rows([100.0 + i for i in range(60)])).volume_ratio30)

    def test_a_crossing_is_found_with_its_date_and_direction(self):
        rising = [100.0 + i for i in range(200)]  # 100 .. 299
        falling = [299.0 - 2 * i for i in range(1, 101)]  # 297 .. 99
        summary = technical.analyze(rows(rising + falling))
        when, direction = summary.sma_cross
        self.assertEqual(direction, "below")  # the 50-day fell under the 200-day
        self.assertGreater(when, D0 + timedelta(days=200))
        self.assertLess(summary.sma[50], summary.sma[200])

    def test_no_crossing_is_reported_as_none(self):
        summary = technical.analyze(rows([100.0] * 200 + [50.0] * 50))
        self.assertLess(summary.sma[50], summary.sma[200])
        self.assertIsNone(summary.sma_cross)


class Describe(unittest.TestCase):
    def test_numbers_and_wording_match_the_calculation(self):
        text = "\n".join(technical.describe(technical.analyze(rows([100.0 + i for i in range(60)]))))
        self.assertIn("latest unbroken stretch of 60 daily points", text)
        self.assertIn("20-day average $149.50: the price is 6.4% above it", text)  # 159 / 149.5 - 1
        self.assertIn("200-day average: n/a (needs 200 unbroken days; have 60)", text)
        self.assertIn("RSI (14 days): 100.0", text)
        self.assertIn("conventions, not tested rules", text)
        self.assertIn("average true range (ATR)", text)
        self.assertIn("They are not signals", text)
        self.assertIn("cannot show that an asset is a good investment", text)

    def test_crossing_wording(self):
        rising = [100.0 + i for i in range(200)]
        falling = [299.0 - 2 * i for i in range(1, 101)]
        text = "\n".join(technical.describe(technical.analyze(rows(rising + falling))))
        self.assertIn("the 50-day is below the 200-day", text)
        self.assertIn("moving below", text)

    def test_no_crossing_wording(self):
        text = "\n".join(technical.describe(technical.analyze(rows([100.0] * 200 + [50.0] * 50))))
        self.assertIn("no crossing in this window", text)


class Breadth(IsolatedTestCase):
    def test_counts_assets_above_their_averages_and_extremes_of_rsi(self):
        db = Database(self.tmp_path / "cio.sqlite3")
        with db.connect() as conn:
            db.start_run(conn, "run1", "coingecko", False, NOW, 3)
            for asset_id, prices in (("up", [100.0 + i for i in range(250)]),
                                     ("down", [400.0 - i for i in range(250)]),
                                     ("short", [10.0 + i for i in range(10)])):
                points = []
                for i, price in enumerate(prices):
                    day = D0 + timedelta(days=i)
                    points.append(DailyPoint("coingecko", asset_id, day, datetime(day.year, day.month, day.day, tzinfo=timezone.utc),
                                             "usd", price, 1e9, 1e6, NOW, "ok", False))
                db.add_history(conn, points, "run1", "raw/x.json")
        counts = technical.market_breadth(db)
        self.assertEqual(counts, {"assets": 3, "with_sma50": 2, "above_sma50": 1, "with_sma200": 2, "above_sma200": 1,
                                  "with_rsi": 2, "overbought": 1, "oversold": 1})


if __name__ == "__main__":
    unittest.main()
