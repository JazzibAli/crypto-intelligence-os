"""Tests for the SVG price chart (cio.charts)."""

from __future__ import annotations

import re
import unittest
from datetime import date, timedelta

from cio.charts import price_chart_svg

D0 = date(2026, 1, 1)


def series(prices, start=D0):
    return [(start + timedelta(days=i), p) for i, p in enumerate(prices)]


def points_of(svg):
    found = re.findall(r"<polyline points='([^']+)'", svg)
    return [[tuple(map(float, pair.split(","))) for pair in group.split()] for group in found]


class Chart(unittest.TestCase):
    def test_too_few_points_gives_a_message_not_a_chart(self):
        for data in ([], series([5.0])):
            html = price_chart_svg(data)
            self.assertNotIn("<svg", html)
            self.assertIn("No chart", html)

    def test_one_line_for_an_unbroken_series(self):
        svg = price_chart_svg(series([1, 2, 3, 2.5]))
        self.assertEqual(len(points_of(svg)), 1)
        self.assertEqual(len(points_of(svg)[0]), 4)

    def test_gaps_split_the_line_and_single_days_become_dots(self):
        data = [(D0, 1.0), (D0 + timedelta(days=1), 2.0), (D0 + timedelta(days=5), 3.0),
                (D0 + timedelta(days=6), 2.0), (D0 + timedelta(days=10), 4.0)]
        svg = price_chart_svg(data)
        self.assertEqual(len(points_of(svg)), 2)  # two stretches of consecutive days
        self.assertEqual(svg.count("<circle"), 1)  # the lone day is a dot, never joined

    def test_every_point_is_inside_the_drawing_and_up_means_higher(self):
        svg = price_chart_svg(series([10, 50, 20, 40, 30]), width=720, height=260)
        (line,) = points_of(svg)
        for x, y in line:
            self.assertTrue(72 <= x <= 720 - 14)
            self.assertTrue(14 <= y <= 260 - 30)
        self.assertLess(line[1][1], line[0][1])  # 50 is drawn higher (smaller y) than 10

    def test_long_price_labels_get_enough_room(self):
        svg = price_chart_svg(series([0.00358491, 0.00653797, 0.0045]))
        left = float(re.search(r"<line x1='([\d.]+)'", svg).group(1))
        self.assertGreaterEqual(left, 7 * len("$0.00653797"))  # the label must not be cut off
        for x, _ in points_of(svg)[0]:
            self.assertGreaterEqual(x, left)

    def test_a_flat_price_does_not_break_the_chart(self):
        svg = price_chart_svg(series([5.0, 5.0, 5.0]))
        self.assertEqual(len(points_of(svg)), 1)
        self.assertNotIn("nan", svg.lower())

    def test_axis_labels_show_the_range_and_the_dates(self):
        svg = price_chart_svg(series([10.0, 250.0, 40.0]))
        for text in ("$250.00", "$10.00", "2026-01-01", "2026-01-03"):
            self.assertIn(text, svg)

    def test_the_label_is_escaped(self):
        svg = price_chart_svg(series([1, 2]), label="<script>alert(1)</script>")
        self.assertNotIn("<script", svg)

    def test_it_is_accessible(self):
        svg = price_chart_svg(series([1, 2]))
        self.assertIn("role='img'", svg)
        self.assertIn("aria-label=", svg)
        self.assertIn("<title>", svg)


class Overlays(unittest.TestCase):
    def test_overlays_are_extra_dashed_lines_inside_the_drawing(self):
        prices = series([10, 12, 11, 13, 12, 14])
        average = [(day, 11.0 + i * 0.4) for i, (day, _) in enumerate(prices)]
        svg = price_chart_svg(prices, overlays=[("average", average, "6 3")])
        self.assertEqual(len(points_of(svg)), 2)  # the price and one overlay
        self.assertEqual(svg.count("stroke-dasharray='6 3'"), 1)
        for line in points_of(svg):
            for x, y in line:
                self.assertTrue(72 <= x <= 720 - 14 and 14 <= y <= 260 - 30)

    def test_overlays_with_gaps_are_split_and_empty_overlays_are_ignored(self):
        prices = series([1, 2, 3, 4, 5, 6])
        overlay = [(D0, 2.0), (D0 + timedelta(days=1), 2.5), (D0 + timedelta(days=4), 3.0), (D0 + timedelta(days=5), 3.5)]
        svg = price_chart_svg(prices, overlays=[("a", overlay, "2 3"), ("b", [], "6 3")])
        self.assertEqual(len(points_of(svg)), 3)  # price + two stretches of the first overlay
        self.assertEqual(svg.count("stroke-dasharray='6 3'"), 0)


if __name__ == "__main__":
    unittest.main()
