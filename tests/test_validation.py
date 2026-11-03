"""Tests for validation and normalization (cio.validation)."""

from __future__ import annotations

import copy
import unittest
from datetime import date, datetime, timedelta, timezone

from cio.records import RawResponse
from cio.validation import validate_history, validate_markets

NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
END = date(2026, 11, 2)


def raw(body, *, kind="markets", fetched_at=NOW, is_mock=False):
    return RawResponse("coingecko", kind, "x", "https://example.test", {}, fetched_at, 200, body, is_mock)


def good_item(**changes):
    item = {
        "id": "alpha", "symbol": "alp", "name": "Alpha", "current_price": 2.0,
        "market_cap": 2000.0, "market_cap_rank": 1, "fully_diluted_valuation": 2200.0,
        "total_volume": 150.0, "circulating_supply": 1000.0, "total_supply": 1100.0,
        "max_supply": None, "last_updated": "2026-11-02T11:59:30.000Z",
    }
    item.update(changes)
    return item


def codes(result):
    return {issue.code for issue in result.issues}


class MarketRows(unittest.TestCase):
    def test_a_good_row_is_ok_and_fully_mapped(self):
        result = validate_markets(raw([good_item()]))
        self.assertEqual(result.issues, [])
        (row,) = result.records
        self.assertEqual((row.asset_id, row.symbol, row.name, row.currency), ("alpha", "alp", "Alpha", "usd"))
        self.assertEqual((row.price, row.market_cap, row.volume_24h, row.market_cap_rank), (2.0, 2000.0, 150.0, 1))
        self.assertIsNone(row.max_supply)  # null stays missing, and is not an error
        self.assertEqual(row.quality_status, "ok")
        self.assertEqual(row.collected_at, NOW)
        self.assertEqual(row.event_time, datetime(2026, 11, 2, 11, 59, 30, tzinfo=timezone.utc))
        self.assertFalse(row.is_mock)

    def test_mock_flag_is_carried_through(self):
        self.assertTrue(validate_markets(raw([good_item()], is_mock=True)).records[0].is_mock)

    def test_input_is_never_modified(self):
        body = [good_item(current_price=-1)]
        before = copy.deepcopy(body)
        validate_markets(raw(body))
        self.assertEqual(body, before)

    def test_body_that_is_not_a_list_is_an_error(self):
        result = validate_markets(raw({"error": "nope"}))
        self.assertEqual(result.records, [])
        self.assertIn("markets_body_not_a_list", codes(result))

    def test_item_that_is_not_an_object_is_rejected(self):
        result = validate_markets(raw(["oops", good_item()]))
        self.assertEqual(len(result.records), 1)
        self.assertEqual(result.rejected, 1)

    def test_row_without_an_id_is_rejected(self):
        for bad in (None, "", "   ", 42):
            with self.subTest(bad=bad):
                result = validate_markets(raw([good_item(id=bad)]))
                self.assertEqual(result.records, [])
                self.assertEqual(result.rejected, 1)
                self.assertIn("missing_id", codes(result))

    def test_duplicate_ids_keep_the_first_entry_even_across_pages(self):
        seen: set[str] = set()
        first = validate_markets(raw([good_item(current_price=2.0)]), seen_ids=seen)
        second = validate_markets(raw([good_item(current_price=99.0)]), seen_ids=seen)
        self.assertEqual(len(first.records), 1)
        self.assertEqual(second.records, [])
        self.assertIn("duplicate_id", codes(second))

    def test_unusable_numbers_become_missing_and_are_flagged(self):
        cases = {
            "negative": -5.0, "zero": 0, "text": "12", "boolean": True, "nan": float("nan"), "inf": float("inf"),
        }
        for label, value in cases.items():
            with self.subTest(label):
                (row,) = validate_markets(raw([good_item(current_price=value)])).records
                self.assertIsNone(row.price)  # never replaced by 0 or a guess
                self.assertEqual(row.quality_status, "flagged")

    def test_missing_required_numbers_are_flagged(self):
        for key, code in (("current_price", "missing_current_price"), ("market_cap", "missing_market_cap"),
                          ("total_volume", "missing_total_volume")):
            with self.subTest(key):
                result = validate_markets(raw([good_item(**{key: None})]))
                self.assertIn(code, codes(result))
                self.assertEqual(result.records[0].quality_status, "flagged")

    def test_optional_numbers_may_be_null_without_complaint(self):
        result = validate_markets(raw([good_item(max_supply=None, fully_diluted_valuation=None, total_supply=None)]))
        self.assertEqual(result.issues, [])

    def test_negative_supply_is_flagged(self):
        result = validate_markets(raw([good_item(circulating_supply=-1)]))
        self.assertIn("out_of_range_circulating_supply", codes(result))
        self.assertIsNone(result.records[0].circulating_supply)

    def test_supply_consistency_checks(self):
        self.assertIn("circulating_exceeds_total",
                      codes(validate_markets(raw([good_item(circulating_supply=2000.0, market_cap=4000.0)]))))
        self.assertIn("total_exceeds_max",
                      codes(validate_markets(raw([good_item(max_supply=500.0)]))))

    def test_market_cap_that_does_not_match_price_times_supply_is_flagged(self):
        self.assertIn("market_cap_mismatch", codes(validate_markets(raw([good_item(market_cap=9_000_000.0)]))))

    def test_invalid_rank_becomes_missing(self):
        for bad in (0, -3, "1", True, 1.5):
            with self.subTest(bad=bad):
                result = validate_markets(raw([good_item(market_cap_rank=bad)]))
                self.assertIsNone(result.records[0].market_cap_rank)
                self.assertIn("invalid_market_cap_rank", codes(result))

    def test_old_data_is_marked_stale(self):
        (row,) = validate_markets(raw([good_item(last_updated="2026-11-02T08:00:00.000Z")])).records
        self.assertEqual(row.quality_status, "stale")

    def test_staleness_threshold_can_be_changed(self):
        item = good_item(last_updated="2026-11-02T11:00:00.000Z")  # one hour old
        self.assertEqual(validate_markets(raw([item]), stale_after=timedelta(minutes=30)).records[0].quality_status, "stale")
        self.assertEqual(validate_markets(raw([item]), stale_after=timedelta(hours=2)).records[0].quality_status, "ok")

    def test_times_that_cannot_be_trusted_are_flagged(self):
        for label, value, code in (
            ("future", "2026-11-02T13:00:00.000Z", "event_time_in_future"),
            ("missing", None, "missing_event_time"),
            ("garbage", "yesterday", "missing_event_time"),
            ("no time zone", "2026-11-02T11:59:30", "missing_event_time"),
        ):
            with self.subTest(label):
                result = validate_markets(raw([good_item(last_updated=value)]))
                self.assertIn(code, codes(result))
                self.assertEqual(result.records[0].quality_status, "flagged")

    def test_missing_symbol_and_name_are_flagged_not_invented(self):
        result = validate_markets(raw([good_item(symbol=None, name="")]))
        self.assertEqual({"missing_symbol", "missing_name"}, codes(result))
        self.assertIsNone(result.records[0].symbol)
        self.assertIsNone(result.records[0].name)


END_STAMP_DAY = timedelta(days=1)


def stamp(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)


def history_body(count=30, end=END):
    days = [end - timedelta(days=count - 1 - i) for i in range(count)]
    stamps = [stamp(d) for d in days]
    body = {
        "prices": [[s, 100.0 + i] for i, s in enumerate(stamps)],
        "market_caps": [[s, 1e9 + i] for i, s in enumerate(stamps)],
        "total_volumes": [[s, 1e6 + i] for i, s in enumerate(stamps)],
    }
    return body, days, stamps


class DailyHistory(unittest.TestCase):
    def check(self, body, *, requested=30, fetched_at=NOW):
        return validate_history(raw(body, kind="history", fetched_at=fetched_at), "alpha", requested_days=requested)

    def test_a_good_series_is_ok(self):
        body, days, _ = history_body(30)
        result = self.check(body)
        self.assertEqual([p.date for p in result.records], days)
        self.assertTrue(all(p.quality_status == "ok" for p in result.records))
        self.assertEqual(result.issues, [])
        first = result.records[0]
        self.assertEqual((first.asset_id, first.currency, first.price), ("alpha", "usd", 100.0))
        self.assertEqual(first.observed_at, datetime(2026, 10, 4, tzinfo=timezone.utc))

    def test_a_right_now_point_is_dropped_and_noted(self):
        body, days, _ = history_body(30)
        now_ms = int(NOW.timestamp() * 1000)
        for name in body:
            body[name].append([now_ms, 123.0])
        result = self.check(body)
        self.assertEqual(len(result.records), 30)  # the partial day is not stored
        (note,) = [i for i in result.issues if i.code == "non_midnight_points_dropped"]
        self.assertEqual(note.severity, "info")

    def test_many_off_midnight_points_are_a_warning(self):
        body, _, stamps = history_body(30)
        for name in body:
            body[name].extend([[stamps[-1] + 3_600_000 * h, 5.0] for h in range(1, 4)])
        result = self.check(body)
        (note,) = [i for i in result.issues if i.code == "non_midnight_points_dropped"]
        self.assertEqual(note.severity, "warning")

    def test_unusable_prices_drop_that_day_only(self):
        body, _, _ = history_body(30)
        body["prices"][4][1] = -5.0
        body["prices"][7][1] = None
        body["prices"][9][1] = 0
        result = self.check(body)
        self.assertEqual(len(result.records), 27)
        self.assertIn("invalid_price_points_dropped", codes(result))

    def test_missing_market_cap_or_volume_is_flagged_not_filled(self):
        body, _, stamps = history_body(30)
        body["market_caps"][3][1] = None
        del body["total_volumes"][5]
        result = self.check(body)
        by_date = {p.date: p for p in result.records}
        self.assertIsNone(by_date[date(2026, 10, 7)].market_cap)
        self.assertEqual(by_date[date(2026, 10, 7)].quality_status, "flagged")
        self.assertIsNone(by_date[date(2026, 10, 9)].volume)
        self.assertEqual({"missing_market_cap_points", "missing_volume_points"}, codes(result))

    def test_repeated_timestamps_keep_the_first_value(self):
        body, _, stamps = history_body(30)
        body["prices"].append([stamps[2], 999.0])
        result = self.check(body)
        self.assertIn("duplicate_points", codes(result))
        self.assertEqual({p.date: p.price for p in result.records}[date(2026, 10, 6)], 102.0)

    def test_malformed_points_are_ignored_and_counted(self):
        body, _, _ = history_body(30)
        body["prices"].extend(["x", [1], [None, 5], [True, 5.0], [1, 2, 3]])
        result = self.check(body)
        self.assertEqual(len(result.records), 30)
        self.assertIn("malformed_points", codes(result))

    def test_gaps_are_reported_once_with_a_count(self):
        body, _, _ = history_body(30)
        for name in body:
            del body[name][10:13]  # three days vanish
        result = self.check(body)
        (gap,) = [i for i in result.issues if i.code == "missing_days"]
        self.assertIn("3 day(s)", gap.message)
        self.assertEqual(len(result.records), 27)

    def test_a_huge_one_day_move_is_flagged_but_kept(self):
        body, _, _ = history_body(30)
        body["prices"][10][1] = 1000.0
        result = self.check(body)
        self.assertIn("extreme_daily_move", codes(result))
        self.assertEqual(len(result.records), 30)

    def test_old_history_is_stale(self):
        body, _, _ = history_body(30)
        result = self.check(body, fetched_at=NOW + timedelta(days=5))
        self.assertIn("history_stale", codes(result))

    def test_short_history_is_only_information(self):
        body, _, _ = history_body(10)
        result = self.check(body, requested=60)
        (note,) = [i for i in result.issues if i.code == "history_shorter_than_requested"]
        self.assertEqual(note.severity, "info")
        self.assertEqual(len(result.records), 10)

    def test_broken_bodies_are_errors(self):
        for label, body in (("not a dict", []), ("missing series", {"prices": []}),
                            ("series not a list", {"prices": 1, "market_caps": [], "total_volumes": []})):
            with self.subTest(label):
                result = self.check(body)
                self.assertEqual(result.records, [])
                self.assertIn("history_body_invalid", codes(result))

    def test_an_empty_series_is_an_error(self):
        result = self.check({"prices": [], "market_caps": [], "total_volumes": []})
        self.assertEqual(result.records, [])
        self.assertIn("no_daily_points", codes(result))

    def test_problems_are_summarised_not_repeated_per_day(self):
        body, _, _ = history_body(300, end=END)
        for i in range(0, 300, 2):
            body["market_caps"][i][1] = None
        result = self.check(body, requested=300)
        self.assertLess(len(result.issues), 5)


if __name__ == "__main__":
    unittest.main()
