"""Tests for the price-history calculations (cio.analytics). Every expected number is worked out by hand."""

from __future__ import annotations

import math
import unittest
from datetime import date, timedelta

from cio import analytics

D0 = date(2026, 1, 1)


def series(prices, start=D0):
    return [(start + timedelta(days=i), p) for i, p in enumerate(prices)]


class Returns(unittest.TestCase):
    def test_simple_returns(self):
        result = analytics.simple_returns(series([100, 110, 99]))
        self.assertEqual([d for d, _ in result], [D0 + timedelta(days=1), D0 + timedelta(days=2)])
        self.assertAlmostEqual(result[0][1], 0.10)
        self.assertAlmostEqual(result[1][1], -0.10)

    def test_nothing_is_calculated_across_a_gap(self):
        gapped = [(D0, 100.0), (D0 + timedelta(days=1), 110.0), (D0 + timedelta(days=5), 200.0)]
        self.assertEqual(len(analytics.simple_returns(gapped)), 1)
        self.assertEqual(len(analytics.log_returns(gapped)), 1)

    def test_log_returns(self):
        self.assertAlmostEqual(analytics.log_returns(series([100, 110]))[0], math.log(1.1))

    def test_too_short_series_have_no_returns(self):
        self.assertEqual(analytics.simple_returns([]), [])
        self.assertEqual(analytics.log_returns(series([100])), [])


class PeriodReturn(unittest.TestCase):
    def test_uses_the_exact_start_day(self):
        data = series([100 + i for i in range(41)])  # day 40 costs 140, day 10 costs 110
        self.assertAlmostEqual(analytics.period_return(data, 30), 140 / 110 - 1)

    def test_not_available_when_history_is_too_short(self):
        self.assertIsNone(analytics.period_return(series([100 + i for i in range(20)]), 30))

    def test_not_available_when_the_start_day_is_missing(self):
        data = [point for point in series([100 + i for i in range(41)]) if point[0] != D0 + timedelta(days=10)]
        self.assertIsNone(analytics.period_return(data, 30))

    def test_empty_series(self):
        self.assertIsNone(analytics.period_return([], 30))


class Drawdown(unittest.TestCase):
    def test_largest_fall_from_a_peak(self):
        drawdown, peak, trough = analytics.max_drawdown(series([100, 120, 90, 110, 80]))
        self.assertAlmostEqual(drawdown, 80 / 120 - 1)
        self.assertEqual((peak, trough), (D0 + timedelta(days=1), D0 + timedelta(days=4)))

    def test_a_rising_series_has_no_fall(self):
        self.assertEqual(analytics.max_drawdown(series([1, 2, 3]))[0], 0.0)

    def test_empty_series(self):
        self.assertIsNone(analytics.max_drawdown([]))


class Volatility(unittest.TestCase):
    def test_sample_standard_deviation_and_annualising(self):
        daily, yearly = analytics.volatility([0.01, -0.01], min_observations=2)
        self.assertAlmostEqual(daily, math.sqrt(0.0002))
        self.assertAlmostEqual(yearly, daily * math.sqrt(365))

    def test_steady_growth_has_no_volatility(self):
        logs = analytics.log_returns(series([100 * 1.01**i for i in range(30)]))
        self.assertAlmostEqual(analytics.volatility(logs)[0], 0.0, places=12)

    def test_too_few_observations(self):
        self.assertIsNone(analytics.volatility([0.01] * 19))
        self.assertIsNotNone(analytics.volatility([0.01, 0.02] * 10))


class BestAndWorst(unittest.TestCase):
    def test_finds_the_extremes(self):
        (best_day, best), (worst_day, worst) = analytics.best_and_worst_day(series([100, 110, 99, 100]))
        self.assertEqual((best_day, round(best, 6)), (D0 + timedelta(days=1), 0.10))
        self.assertEqual((worst_day, round(worst, 6)), (D0 + timedelta(days=2), -0.10))

    def test_not_available_without_returns(self):
        self.assertIsNone(analytics.best_and_worst_day(series([100])))


class MissingDays(unittest.TestCase):
    def test_counts_gaps(self):
        points = [(D0 + timedelta(days=d), 1.0) for d in (0, 1, 4, 6)]
        self.assertEqual(analytics.missing_days(points), 3)
        self.assertEqual(analytics.missing_days(series([1, 2, 3])), 0)
        self.assertEqual(analytics.missing_days(series([1])), 0)


if __name__ == "__main__":
    unittest.main()
