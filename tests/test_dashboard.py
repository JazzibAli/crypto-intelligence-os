"""Tests for the generated dashboard pages (cio.dashboard)."""

from __future__ import annotations

import re
from datetime import timedelta
from html.parser import HTMLParser
from pathlib import Path

from cio.dashboard import build_dashboard
from cio.pipeline import run_ingest
from cio.screener import ScreenConfig
from cio.storage import Database
from helpers import IsolatedTestCase
from test_pipeline import START, Clock, RecordingProvider
from test_report import seed


class Page(HTMLParser):
    """Collects what a browser would see: tags, links, attributes and visible text."""

    def __init__(self, text):
        super().__init__()
        self.tags, self.hrefs, self.attrs, self.chunks = [], [], set(), []
        self._skip = 0
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        for name, value in attrs:
            self.attrs.add(name)
            if name == "href":
                self.hrefs.append(value)
        if tag in ("style", "title") and False:
            self._skip += 1

    def handle_data(self, data):
        self.chunks.append(data)

    @property
    def text(self):
        return re.sub(r"\s+", " ", " ".join(self.chunks))


def read(path):
    return Path(path).read_text(encoding="utf-8")


class DashboardCase(IsolatedTestCase):
    """Shared set-up: a temporary data folder and helpers to ingest sample data and build the pages."""

    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.root = self.tmp_path / "data" / "mock"
        self.db = Database(self.root / "cio.sqlite3")
        self.out = self.root / "dashboard"

    def ingest(self, **options):
        provider_options = {k: options.pop(k) for k in ("tweak_markets",) if k in options}
        options.setdefault("top", 12)
        options.setdefault("days", 200)
        run_ingest(RecordingProvider(self.clock, **provider_options), self.root, clock=self.clock, **options)

    def build(self, now=START, mode="mock", db=None, **kwargs):
        config = kwargs.pop("config", ScreenConfig())
        return build_dashboard(db or self.db, config, mode, now, self.out, **kwargs)



class DashboardTests(DashboardCase):
    # ---- structure ----
    def test_writes_an_overview_and_a_page_for_each_of_the_largest_assets(self):
        self.ingest()
        written = self.build(asset_pages=5)
        names = sorted(p.name for p in written)
        self.assertEqual(names, ["index.html"] + [f"mock-coin-00{i}.html" for i in range(1, 6)])
        self.assertTrue((self.out / "index.html").is_file())

    def test_pages_are_self_contained_and_cannot_run_code(self):
        self.ingest()
        for path in self.build(asset_pages=3):
            text = read(path)
            page = Page(text)
            with self.subTest(page=path.name):
                for forbidden in ("<script", "<link", "<iframe", "<img", "<object", "<embed", "url(", "@import", " src="):
                    self.assertNotIn(forbidden, text)
                self.assertTrue({"script", "link", "iframe", "img"}.isdisjoint(page.tags))
                self.assertIn("Content-Security-Policy", text)
                self.assertIn("default-src 'none'", text)
                self.assertTrue(text.startswith("<!doctype html>"))
                self.assertIn("<meta name='viewport'", text)

    def test_every_link_between_pages_works(self):
        self.ingest()
        for path in self.build(asset_pages=4):
            for href in Page(read(path)).hrefs:
                with self.subTest(page=path.name, href=href):
                    self.assertFalse(href.startswith("http"))  # mock pages link to nothing outside
                    self.assertTrue((path.parent / href).resolve().is_file())

    def test_only_assets_with_pages_are_links(self):
        self.ingest()
        self.build(asset_pages=3)
        links = {h for h in Page(read(self.out / "index.html")).hrefs}
        self.assertEqual(links, {f"assets/mock-coin-00{i}.html" for i in (1, 2, 3)})

    def test_regenerating_removes_pages_from_earlier_runs(self):
        self.ingest()
        self.build(asset_pages=5)
        self.build(asset_pages=2)
        self.assertEqual(sorted(p.name for p in (self.out / "assets").glob("*.html")),
                         ["mock-coin-001.html", "mock-coin-002.html"])

    # ---- honesty about the data ----
    def test_mock_pages_are_clearly_labelled(self):
        self.ingest()
        for path in self.build(asset_pages=2):
            text = Page(read(path)).text
            self.assertIn("MOCK DATA", text)
            self.assertIn("not investment advice", text)
            self.assertNotIn("Data provided by CoinGecko", text)

    def test_live_pages_carry_attribution_and_the_call_counter(self):
        live_db = Database(self.tmp_path / "data" / "live" / "cio.sqlite3")
        seed(live_db, [100.0 + i for i in range(60)])
        self.out = self.tmp_path / "data" / "live" / "dashboard"
        written = self.build(mode="live", db=live_db, config=ScreenConfig(min_history_days=30))
        index = Page(read(self.out / "index.html"))
        self.assertIn("Data provided by CoinGecko", index.text)
        self.assertIn("API calls counted by cio this month", index.text)
        self.assertIn("https://www.coingecko.com", index.hrefs)
        self.assertNotIn("MOCK DATA", index.text)
        self.assertEqual(len(written), 2)  # overview plus one asset page

    def test_freshness_is_measured_at_generation_time_and_says_so(self):
        self.ingest()
        label = re.compile(r"<span class='chip (?:ok|bad)'>(FRESH|STALE)</span>")
        self.build(now=START + timedelta(minutes=10))
        html = read(self.out / "index.html")
        self.assertEqual(label.findall(html), ["FRESH", "FRESH"])  # snapshot and history
        self.assertIn("This page is static", Page(html).text)
        self.build(now=START + timedelta(days=4))
        self.assertEqual(label.findall(read(self.out / "index.html")), ["STALE", "STALE"])

    def test_the_screener_section_repeats_the_cautions(self):
        self.ingest()
        self.build()
        text = Page(read(self.out / "index.html")).text
        self.assertIn("not investment rules", text)
        self.assertIn("Not checked yet because no data source exists", text)
        self.assertIn("would never mean", text)

    def test_outcome_counts_follow_the_thresholds(self):
        self.ingest()
        self.build(config=ScreenConfig(min_market_cap=100e9))
        text = Page(read(self.out / "index.html")).text
        self.assertRegex(text, r"Reject 9 Further research 3 Eligible for human consideration 0")

    def test_market_totals_match_the_database(self):
        self.ingest()
        self.build()
        with self.db.connect() as conn:
            rows = self.db.latest_snapshots(conn, 1000)
        from cio.formatting import money
        text = Page(read(self.out / "index.html")).text
        self.assertIn(money(sum(r["market_cap"] for r in rows)), text)
        self.assertIn(money(sum(r["volume_24h"] for r in rows)), text)
        self.assertIn("not the whole crypto market", text)

    def test_data_problems_are_listed(self):
        def damage(rows):
            rows[1]["current_price"] = -1
            return rows

        self.ingest(tweak_markets=damage, skip_history=True)
        self.build()
        text = Page(read(self.out / "index.html")).text
        self.assertIn("out_of_range_current_price", text)

    # ---- safety against hostile provider text ----
    def test_provider_text_can_never_become_html(self):
        def hostile(rows):
            rows[0]["name"] = "<script>alert('name')</script>"
            rows[0]["symbol"] = "<b onmouseover=alert(1)>"
            rows[1]["id"] = "<img src=x onerror=alert(2)>"
            return rows

        self.ingest(tweak_markets=hostile)
        written = self.build(asset_pages=12)
        for path in written:
            text = read(path)
            self.assertNotIn("<script", text)
            self.assertNotIn("<img", text)
            self.assertNotIn("onmouseover=alert(1)>", text)
        self.assertIn("&lt;script&gt;", read(self.out / "index.html"))
        self.assertTrue(all("<" not in p.name and ">" not in p.name for p in written))

    # ---- asset pages ----
    def test_asset_page_has_the_chart_the_facts_and_all_report_sections(self):
        self.ingest()
        self.build(asset_pages=1)
        text = read(self.out / "assets" / "mock-coin-001.html")
        page = Page(text)
        self.assertIn("<svg", text)
        self.assertIn("../index.html", page.hrefs)
        self.assertEqual(text.count("<h2>"), 21)  # the chart section plus the 20 report sections
        for number in (1, 12, 20):
            self.assertIn(f"{number}. ", page.text)
        self.assertIn("Screen outcome", page.text)
        self.assertIn("Days with no data are left as gaps", page.text)

    def test_asset_without_history_has_no_chart_but_still_works(self):
        self.ingest(skip_history=True)
        self.build(asset_pages=1)
        text = read(self.out / "assets" / "mock-coin-001.html")
        self.assertNotIn("<svg", text)
        self.assertIn("No chart", text)
        self.assertIn("no daily history has been collected", text)

    # ---- empty states ----
    def test_without_a_database_the_overview_says_there_is_no_data(self):
        written = self.build()
        self.assertEqual([p.name for p in written], ["index.html"])
        self.assertIn("No data yet", Page(read(self.out / "index.html")).text)
        self.assertFalse(self.db.path.exists())  # building the dashboard must not create a database

    def test_an_empty_database_says_the_same(self):
        with self.db.connect():
            pass
        self.build()
        self.assertIn("No data yet", Page(read(self.out / "index.html")).text)


class DashboardTechnical(DashboardCase):

    def test_asset_chart_shows_the_moving_averages_with_a_legend(self):
        self.ingest(days=250)
        self.build(asset_pages=1)
        text = read(self.out / "assets" / "mock-coin-001.html")
        self.assertEqual(text.count("stroke-dasharray='6 3'"), 1)  # 50-day average
        self.assertEqual(text.count("stroke-dasharray='2 3'"), 1)  # 200-day average
        self.assertIn("Dashed line: 50-day average. Dotted line: 200-day average.", Page(text).text)

    def test_short_history_draws_no_averages(self):
        self.ingest(days=30)
        self.build(asset_pages=1)
        text = read(self.out / "assets" / "mock-coin-001.html")
        self.assertNotIn("stroke-dasharray", text)
        self.assertNotIn("Dashed line", Page(text).text)

    def test_overview_shows_market_breadth_with_its_caution(self):
        self.ingest(days=250)
        self.build()
        text = Page(read(self.out / "index.html")).text
        self.assertIn("Market breadth", text)
        self.assertRegex(text, r"Above their 50-day average \d+ of 12 \(\d+%\)")
        self.assertRegex(text, r"Above their 200-day average \d+ of 12 \(\d+%\)")
        self.assertIn("It describes the past and is not a prediction", text)

    def test_breadth_without_history_says_not_enough_history(self):
        self.ingest(skip_history=True)
        self.build()
        self.assertIn("n/a (not enough history)", Page(read(self.out / "index.html")).text)


class DashboardUnlocks(DashboardCase):
    def add(self, days_ahead, tokens=1_000_000.0, source="https://example.test/schedule", note=None):
        with self.db.connect() as conn:
            self.db.add_unlock(conn, "mock-coin-001", START.date() + timedelta(days=days_ahead), tokens, source, note, START)

    def text(self):
        return Page(read(self.out / "index.html")).text

    def test_no_entries_says_that_is_not_evidence(self):
        self.ingest()
        self.build()
        self.assertIn("not evidence that none exist", self.text())

    def test_unlocks_in_the_next_90_days_are_listed_with_status(self):
        self.ingest()
        self.add(30)
        self.add(200, tokens=7_777_777.0)  # too far ahead for this table
        self.build()
        text = self.text()
        self.assertIn("Token unlocks you entered (next 90 days)", text)
        self.assertIn("1,000,000", text)
        self.assertNotIn("7,777,777", text)
        self.assertIn("unverified", text)
        self.assertIn("https://example.test/schedule", text)
        self.assertIn("not necessarily sold", text)

    def test_entered_text_can_never_become_html(self):
        self.ingest()
        self.add(10, source="https://example.test/<script>alert(1)</script>", note="<img src=x onerror=alert(2)>")
        self.build()
        html = read(self.out / "index.html")
        self.assertNotIn("<script", html)
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img src=x onerror=alert(2)&gt;", html)
