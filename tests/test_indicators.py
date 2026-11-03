"""Tests for the indicator maths (cio.indicators). Every expected number is worked out by hand."""

from __future__ import annotations

import math
import random
import unittest

from cio import indicators as ind


class MovingAverages(unittest.TestCase):
    def test_simple_moving_average(self):
        self.assertEqual(ind.sma_series([1, 2, 3, 4], 2), [None, 1.5, 2.5, 3.5])
        self.assertEqual(ind.sma_series([4, 6], 1), [4.0, 6.0])
        self.assertEqual(ind.sma_series([1, 2], 5), [None, None])

    def test_exponential_moving_average(self):
        # seed = mean(1,2,3) = 2; then 4 x 0.5 + 2 x 0.5 = 3; then 5 x 0.5 + 3 x 0.5 = 4
        self.assertEqual(ind.ema_series([1, 2, 3, 4, 5], 3), [None, None, 2.0, 3.0, 4.0])
        self.assertEqual(ind.ema_series([1, 2], 3), [None, None])

    def test_window_must_be_positive(self):
        for function in (ind.sma_series, ind.ema_series):
            with self.assertRaises(ValueError):
                function([1, 2, 3], 0)


class Rsi(unittest.TestCase):
    def test_wilder_smoothing_by_hand(self):
        # changes +1, -0.5, +1.5 with n=2.
        # first averages: gain (1+0)/2 = 0.5, loss (0+0.5)/2 = 0.25, RS = 2, RSI = 100 - 100/3
        # next: gain (0.5x1 + 1.5)/2 = 1.0, loss (0.25x1 + 0)/2 = 0.125, RS = 8, RSI = 100 - 100/9
        result = ind.rsi_series([10, 11, 10.5, 12], 2)
        self.assertEqual(result[:2], [None, None])
        self.assertAlmostEqual(result[2], 100 - 100 / 3)
        self.assertAlmostEqual(result[3], 100 - 100 / 9)

    def test_only_gains_is_100_and_only_losses_is_0(self):
        self.assertEqual(ind.rsi_series([1, 2, 3, 4, 5, 6], 3)[3:], [100.0, 100.0, 100.0])
        self.assertEqual(ind.rsi_series([6, 5, 4, 3, 2, 1], 3)[3:], [0.0, 0.0, 0.0])

    def test_no_movement_is_undefined_not_a_guess(self):
        self.assertEqual(ind.rsi_series([5, 5, 5, 5, 5], 2), [None] * 5)

    def test_too_short_is_undefined(self):
        self.assertEqual(ind.rsi_series([1, 2, 3], 3), [None, None, None])

    def test_always_between_0_and_100(self):
        rng = random.Random(7)
        prices = [100.0]
        for _ in range(300):
            prices.append(prices[-1] * math.exp(rng.gauss(0, 0.05)))
        values = [v for v in ind.rsi_series(prices, 14) if v is not None]
        self.assertEqual(len(values), 300 - 13)
        self.assertTrue(all(0 <= v <= 100 for v in values))


class Macd(unittest.TestCase):
    def test_a_steady_climb_has_a_constant_macd_by_hand(self):
        # EMA(2) of 1..6 is 1.5, 2.5, 3.5, 4.5, 5.5 and EMA(3) is 2, 3, 4, 5, so the line is 0.5 throughout.
        line, signal, hist = ind.macd_series([1, 2, 3, 4, 5, 6], fast=2, slow=3, signal=2)
        self.assertEqual(line, [None, None, 0.5, 0.5, 0.5, 0.5])
        self.assertEqual(signal, [None, None, None, 0.5, 0.5, 0.5])
        self.assertEqual(hist, [None, None, None, 0.0, 0.0, 0.0])

    def test_too_short_is_undefined(self):
        line, signal, hist = ind.macd_series([1, 2, 3], fast=2, slow=5, signal=2)
        self.assertEqual((line, signal, hist), ([None] * 3, [None] * 3, [None] * 3))


class Bands(unittest.TestCase):
    def test_bollinger_bands_by_hand(self):
        # mean 3, population std = sqrt(2), bands 3 +/- 2 sqrt(2)
        middle, upper, lower, percent_b = ind.bollinger_latest([1, 2, 3, 4, 5], 5)
        self.assertAlmostEqual(middle, 3.0)
        self.assertAlmostEqual(upper, 3 + 2 * math.sqrt(2))
        self.assertAlmostEqual(lower, 3 - 2 * math.sqrt(2))
        self.assertAlmostEqual(percent_b, (5 - lower) / (upper - lower))

    def test_flat_or_short_series_have_no_bands(self):
        self.assertIsNone(ind.bollinger_latest([5, 5, 5, 5], 4))
        self.assertIsNone(ind.bollinger_latest([1, 2], 5))

    def test_range_position(self):
        self.assertEqual(ind.range_position([3, 1, 2, 5, 4], 5), (1, 5, 0.75))
        low, high, position = ind.range_position([3, 1, 2, 5, 4], 3)
        self.assertEqual((low, high), (2, 5))
        self.assertAlmostEqual(position, 2 / 3)
        self.assertIsNone(ind.range_position([4, 4, 4], 3))
        self.assertIsNone(ind.range_position([1, 2], 3))


class Crossings(unittest.TestCase):
    def test_finds_the_last_crossing_and_its_direction(self):
        a = [1, 3, 3, 1, 1, 3]
        self.assertEqual(ind.last_cross(a, [2] * 6), (5, "above"))
        self.assertEqual(ind.last_cross(a[:5], [2] * 5), (3, "below"))

    def test_touching_without_crossing_is_not_a_cross(self):
        self.assertIsNone(ind.last_cross([3, 2, 3], [2, 2, 2]))

    def test_the_first_side_is_not_a_crossing(self):
        self.assertIsNone(ind.last_cross([5, 6, 7], [1, 1, 1]))

    def test_undefined_values_are_skipped(self):
        self.assertEqual(ind.last_cross([None, 1, 3], [None, 2, 2]), (2, "above"))


class Volatility(unittest.TestCase):
    def test_annualised_volatility_by_hand(self):
        prices = [100.0, 100.0 * math.exp(0.01), 100.0]  # log returns +0.01 and -0.01
        expected = math.sqrt(0.0002) * math.sqrt(365)  # sample std of (+0.01, -0.01), then x sqrt(365)
        self.assertAlmostEqual(ind.annualised_volatility(prices, 2), expected)

    def test_steady_growth_has_none(self):
        self.assertAlmostEqual(ind.annualised_volatility([100 * 1.01**i for i in range(10)], 5), 0.0, places=12)

    def test_needs_n_plus_one_prices(self):
        self.assertIsNone(ind.annualised_volatility([1, 2, 3], 3))


if __name__ == "__main__":
    unittest.main()
