"""Tests for tokenomics (cio.tokenomics). Expected numbers are worked out by hand."""

from __future__ import annotations

import unittest
from datetime import date, timedelta

from cio import tokenomics as tk
from cio.core.exceptions import InputError

D0 = date(2026, 1, 1)
TODAY = date(2026, 11, 2)


def caps(supply, price=10.0, start=D0):
    return [(start + timedelta(days=i), price, price * s) for i, s in enumerate(supply)]


def snapshot(**changes):
    row = dict(price=2_000_000.0, market_cap=1_000_000_000.0, volume_24h=500_000_000.0, circulating_supply=500.0,
               total_supply=1000.0, max_supply=2000.0, fully_diluted_valuation=4_000_000_000.0)
    row.update(changes)
    return row


def unlock(when, tokens, source="https://example.test/schedule", note=None, unlock_id=1):
    return {"id": unlock_id, "asset_id": "alpha", "unlock_date": when.isoformat(), "token_amount": tokens,
            "source_url": source, "note": note}


class ImpliedSupply(unittest.TestCase):
    def test_market_cap_divided_by_price(self):
        rows = [(D0, 2.0, 100.0), (D0 + timedelta(days=1), 4.0, None), (D0 + timedelta(days=2), 0.0, 5.0),
                (D0 + timedelta(days=3), 5.0, 0.0), (D0 + timedelta(days=4), 5.0, 250.0)]
        self.assertEqual(tk.implied_supply(rows), [(D0, 50.0), (D0 + timedelta(days=4), 50.0)])  # unusable days left out

    def test_change_over_exact_days(self):
        series = tk.implied_supply(caps([100 + i for i in range(41)]))
        self.assertAlmostEqual(tk.supply_change(series, 30), 140 / 110 - 1)

    def test_no_guessing_when_a_day_is_missing(self):
        series = tk.implied_supply(caps([100 + i for i in range(41)]))
        self.assertIsNone(tk.supply_change(series, 50))
        self.assertIsNone(tk.supply_change([], 30))
        without = [p for p in series if p[0] != D0 + timedelta(days=10)]
        self.assertIsNone(tk.supply_change(without, 30))

    def test_whole_window_change(self):
        series = tk.implied_supply(caps([100, 110, 121]))
        change, span = tk.full_window_change(series)
        self.assertAlmostEqual(change, 0.21)
        self.assertEqual(span, 2)
        self.assertIsNone(tk.full_window_change(series[:1]))


class UnlockInput(unittest.TestCase):
    def check(self, date_text="2026-12-31", amount=1000.0, source="https://example.test/page"):
        return tk.check_unlock_input(date_text, amount, source, TODAY)

    def test_a_good_entry(self):
        self.assertEqual(self.check(), date(2026, 12, 31))
        self.assertEqual(self.check(source="  https://example.test/page  "), date(2026, 12, 31))

    def test_bad_dates(self):
        for bad in ("tomorrow", "2026-13-01", "31/12/2026", "", "2001-01-01", "2200-01-01"):
            with self.subTest(bad=bad):
                with self.assertRaises(InputError):
                    self.check(date_text=bad)

    def test_bad_amounts(self):
        for bad in (0.0, -5.0, float("nan")):
            with self.subTest(bad=bad):
                with self.assertRaises(InputError):
                    self.check(amount=bad)

    def test_a_proper_web_address_is_required_as_the_source(self):
        for bad in ("", "my notes", "ftp://example.test/x", "javascript:alert(1)", "https://", "file:///etc/passwd"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(InputError, "source is required"):
                    self.check(source=bad)


class UnlockImpact(unittest.TestCase):
    def test_numbers_by_hand(self):
        row = dict(price=2.0, circulating_supply=10_000_000.0, market_cap=20_000_000.0, volume_24h=5_000_000.0)
        impact = tk.unlock_impact({"token_amount": 1_000_000.0}, row)
        self.assertAlmostEqual(impact["share_of_circulating"], 0.1)
        self.assertAlmostEqual(impact["value"], 2_000_000.0)
        self.assertAlmostEqual(impact["share_of_market_cap"], 0.1)
        self.assertAlmostEqual(impact["times_daily_volume"], 0.4)

    def test_anything_missing_stays_missing(self):
        impact = tk.unlock_impact({"token_amount": 5.0}, dict(price=None, circulating_supply=None, market_cap=None, volume_24h=None))
        self.assertEqual(set(impact.values()), {None})

    def test_upcoming_includes_both_ends_of_the_window(self):
        items = [unlock(TODAY - timedelta(days=1), 1), unlock(TODAY, 2), unlock(TODAY + timedelta(days=30), 3),
                 unlock(TODAY + timedelta(days=31), 4)]
        self.assertEqual([u["token_amount"] for u in tk.upcoming(items, TODAY, 30)], [2, 3])


class Describe(unittest.TestCase):
    def text(self, row=None, supply=None, unlocks=None):
        row = row or snapshot()
        return "\n".join(tk.describe(row, caps(supply) if supply else [], unlocks or [], TODAY))

    def test_supply_and_dilution_figures(self):
        text = self.text()
        self.assertIn("Circulating supply: 500", text)
        self.assertIn("Circulating / total supply: 50.0%", text)
        self.assertIn("Circulating / maximum supply: 25.0%", text)
        self.assertIn("Not circulating yet: 75.0% of the maximum supply", text)
        self.assertIn("FDV is 4.00x the market cap", text)
        self.assertIn("provider-reported", text)
        self.assertNotIn("differs by more than 5%", text)  # price x max supply = 4,000,000,000 = FDV

    def test_a_disagreeing_fdv_is_noted(self):
        self.assertIn("differs by more than 5%", self.text(snapshot(fully_diluted_valuation=9_000_000_000.0)))

    def test_missing_figures_show_as_not_available_never_zero(self):
        text = self.text(snapshot(circulating_supply=None, total_supply=None, max_supply=None, fully_diluted_valuation=None))
        self.assertIn("Circulating supply: n/a", text)
        self.assertIn("Maximum supply: n/a", text)
        self.assertNotIn("Not circulating yet", text)

    def test_implied_supply_growth_by_hand(self):
        text = self.text(supply=[1000 + i for i in range(100)])
        self.assertIn(f"30 days: {(1099 / 1069 - 1) * 100:+.1f}%", text)  # day 99 versus day 69
        self.assertIn("90 days: +", text)
        self.assertIn("180 days: n/a", text)
        self.assertIn("Whole stored window (99 days): +9.9%", text)
        self.assertIn(f"about {((1099 / 1000) ** (365 / 99) - 1) * 100:+.1f}% a year", text)
        self.assertIn("implied, not reported", text)
        self.assertIn("Enterprise-only", text)

    def test_no_history_means_no_growth_figure(self):
        self.assertIn("Supply growth: n/a", self.text())

    def test_no_unlocks_is_not_evidence_of_no_unlocks(self):
        text = self.text()
        self.assertIn("none entered for this asset. That is NOT evidence that none exist", text)

    def test_unlocks_are_shown_with_their_scale_and_source(self):
        items = [unlock(TODAY + timedelta(days=20), 100.0, note="x", unlock_id=1),
                 unlock(TODAY + timedelta(days=200), 50.0, source="https://example.test/two", unlock_id=2)]
        text = self.text(unlocks=items)
        self.assertIn(f"{TODAY + timedelta(days=20)}: 100 tokens, 20.0% of circulating supply, worth $200.00M at today's price", text)
        self.assertIn("20.0% of market cap", text)  # 200M / 1B
        self.assertIn("0.40x the latest 24-hour volume", text)  # 200M / 500M
        self.assertIn("Source: https://example.test/two", text)
        self.assertIn("Within 30 days: 100 tokens (20.0% of circulating supply)", text)
        self.assertIn("Within 365 days: 150 tokens (30.0% of circulating supply)", text)
        self.assertIn("user-entered, unverified", text)
        self.assertIn("not necessarily sold", text)

    def test_only_far_future_or_past_unlocks_are_reported_as_none_soon(self):
        text = self.text(unlocks=[unlock(TODAY + timedelta(days=500), 10.0), unlock(TODAY - timedelta(days=5), 10.0)])
        self.assertIn("2 entered, none in the next 365 days", text)

    def test_unavailable_items_are_listed_honestly(self):
        text = self.text()
        for item in ("insider allocations", "vesting schedules", "treasury holdings", "staking emissions", "burns and buybacks"):
            self.assertIn(item, text)


if __name__ == "__main__":
    unittest.main()
