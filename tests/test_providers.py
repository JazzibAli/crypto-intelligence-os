"""Tests for the mock provider and the CoinGecko provider (no real network is used)."""

from __future__ import annotations

import contextlib
import io
import json
import urllib.parse
from datetime import datetime, timezone

from cio.core.config import Secret, load_settings
from cio.core.logging_setup import setup_logging
from cio.providers.base import ProviderAuthError, ProviderError
from cio.providers.coingecko import BASE_URL, CoinGeckoProvider, TransportError, TransportResult
from cio.providers.mock import MockProvider
from cio.validation import validate_history, validate_markets
from helpers import IsolatedTestCase

NOW = datetime(2026, 11, 2, 12, 0, tzinfo=timezone.utc)
KEY = "CG-fake-key-for-tests-123456"


class MockProviderTests(IsolatedTestCase):
    def setUp(self):
        super().setUp()
        self.provider = MockProvider(clock=lambda: NOW)

    def test_everything_is_obviously_fake(self):
        (page,) = self.provider.fetch_markets(10)
        self.assertTrue(page.is_mock)
        self.assertTrue(page.url.startswith("mock://"))
        for row in page.body:
            self.assertTrue(row["id"].startswith("mock-coin-"))
            self.assertTrue(row["name"].startswith("MOCK"))

    def test_more_than_one_page_when_asked_for_many(self):
        pages = self.provider.fetch_markets(300)
        self.assertEqual([len(p.body) for p in pages], [250, 50])
        self.assertEqual(pages[1].body[0]["market_cap_rank"], 251)

    def test_data_is_repeatable(self):
        again = MockProvider(clock=lambda: NOW)
        self.assertEqual(self.provider.fetch_markets(5)[0].body, again.fetch_markets(5)[0].body)
        self.assertEqual(self.provider.fetch_history("mock-coin-003", 20).body,
                         again.fetch_history("mock-coin-003", 20).body)

    def test_mock_data_passes_the_real_validators_cleanly(self):
        pages = self.provider.fetch_markets(30)
        result = validate_markets(pages[0])
        self.assertEqual([i for i in result.issues if i.severity != "info"], [])
        self.assertEqual(len(result.records), 30)
        history = self.provider.fetch_history("mock-coin-001", 40)
        checked = validate_history(history, "mock-coin-001", requested_days=40)
        self.assertEqual([i for i in checked.issues if i.severity != "info"], [])
        self.assertEqual(len(checked.records), 40)
        self.assertTrue(all(p.is_mock for p in checked.records))

    def test_history_ends_where_the_market_list_says(self):
        (page,) = self.provider.fetch_markets(3)
        checked = validate_history(self.provider.fetch_history("mock-coin-002", 15), "mock-coin-002", requested_days=15)
        self.assertAlmostEqual(checked.records[-1].price, page.body[1]["current_price"])

    def test_unknown_asset_is_an_error(self):
        with self.assertRaises(ProviderError):
            self.provider.fetch_history("bitcoin", 10)

    def test_never_uses_the_network(self):
        self.provider.fetch_markets(3)
        self.assertEqual(self.provider.calls_made, 0)


class FakeClock:
    """Stands in for time: sleeping just moves the clock forward."""

    def __init__(self):
        self.now = 1000.0
        self.sleeps: list[float] = []

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class FakeTransport:
    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls: list[tuple[str, dict, float]] = []

    def __call__(self, url, headers, timeout):
        self.calls.append((url, dict(headers), timeout))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def ok(body):
    return TransportResult(200, {}, json.dumps(body).encode())


def status(code, body=b"", headers=None):
    return TransportResult(code, headers or {}, body)


class CoinGeckoTests(IsolatedTestCase):
    def make(self, *responses, **options):
        self.clock = FakeClock()
        self.transport = FakeTransport(*responses)
        options.setdefault("calls_per_minute", 100)
        return CoinGeckoProvider(
            Secret(KEY), transport=self.transport, sleep=self.clock.sleep,
            monotonic=self.clock.monotonic, clock=lambda: NOW, **options,
        )

    def query(self, index=0):
        url = self.transport.calls[index][0]
        return urllib.parse.urlparse(url), urllib.parse.parse_qs(urllib.parse.urlparse(url).query)

    # ---- what we send ----
    def test_market_request_matches_the_documented_endpoint(self):
        provider = self.make(ok([]))
        (page,) = provider.fetch_markets(100)
        parsed, params = self.query()
        self.assertEqual(f"{parsed.scheme}://{parsed.netloc}{parsed.path}", f"{BASE_URL}/coins/markets")
        self.assertEqual(params["vs_currency"], ["usd"])
        self.assertEqual(params["order"], ["market_cap_desc"])
        self.assertEqual(params["per_page"], ["100"])
        self.assertEqual(params["page"], ["1"])
        self.assertEqual((page.kind, page.name, page.http_status, page.is_mock), ("markets", "page-1", 200, False))

    def test_api_key_goes_in_the_header_and_never_in_the_url_or_record(self):
        provider = self.make(ok([]))
        (page,) = provider.fetch_markets(10)
        url, headers, _ = self.transport.calls[0]
        self.assertEqual(headers["x-cg-demo-api-key"], KEY)
        self.assertNotIn(KEY, url)
        self.assertNotIn(KEY, json.dumps(page.params))
        self.assertNotIn(KEY, page.url)
        self.assertNotIn("?", page.url)

    def test_many_assets_are_fetched_page_by_page(self):
        provider = self.make(ok([]), ok([]))
        pages = provider.fetch_markets(300)
        self.assertEqual([p.name for p in pages], ["page-1", "page-2"])
        self.assertEqual(self.query(0)[1]["per_page"], ["250"])
        self.assertEqual(self.query(1)[1]["page"], ["2"])
        self.assertEqual(provider.calls_made, 2)

    def test_history_request_asks_for_daily_data(self):
        provider = self.make(ok({"prices": []}))
        raw = provider.fetch_history("usd-coin", 365)
        parsed, params = self.query()
        self.assertTrue(parsed.path.endswith("/coins/usd-coin/market_chart"))
        self.assertEqual((params["days"], params["interval"], params["vs_currency"]), (["365"], ["daily"], ["usd"]))
        self.assertEqual((raw.kind, raw.name), ("history", "usd-coin"))

    def test_unusual_asset_ids_cannot_change_the_request_path(self):
        provider = self.make(ok({}))
        provider.fetch_history("weird id/../x", 5)
        self.assertIn("weird%20id%2F..%2Fx", self.transport.calls[0][0])

    def test_response_body_is_kept_unchanged(self):
        body = [{"id": "a", "extra_field": [1, 2, {"deep": True}]}]
        (page,) = self.make(ok(body)).fetch_markets(1)
        self.assertEqual(page.body, body)
        self.assertEqual(page.fetched_at, NOW)

    # ---- pacing and retries ----
    def test_calls_are_spaced_out(self):
        provider = self.make(ok([]), ok([]), ok([]), calls_per_minute=30)
        for _ in range(3):
            provider.fetch_markets(1)
        self.assertEqual(self.clock.sleeps, [2.0, 2.0])

    def test_server_errors_are_retried_with_growing_waits(self):
        provider = self.make(status(500), status(503), ok([]))
        provider.fetch_markets(1)
        self.assertEqual(provider.calls_made, 3)
        self.assertEqual(self.clock.sleeps, [2.0, 4.0])

    def test_rate_limit_waits_longer_and_obeys_retry_after(self):
        provider = self.make(status(429), ok([]))
        provider.fetch_markets(1)
        self.assertEqual(self.clock.sleeps, [15.0])
        provider = self.make(status(429, headers={"Retry-After": "40"}), ok([]))
        provider.fetch_markets(1)
        self.assertEqual(self.clock.sleeps, [40.0])

    def test_waits_never_exceed_two_minutes(self):
        provider = self.make(status(429, headers={"retry-after": "100000"}), ok([]))
        provider.fetch_markets(1)
        self.assertEqual(self.clock.sleeps, [120.0])

    def test_gives_up_after_the_retry_limit(self):
        provider = self.make(status(500), status(500), status(500), max_retries=2)
        with self.assertRaisesRegex(ProviderError, "gave up after 3 attempts"):
            provider.fetch_markets(1)
        self.assertEqual(provider.calls_made, 3)

    def test_network_problems_and_bad_json_are_retried(self):
        provider = self.make(TransportError("connection reset"), status(200, b"<html>oops</html>"), ok([]))
        provider.fetch_markets(1)
        self.assertEqual(provider.calls_made, 3)

    def test_persistent_bad_json_is_an_error(self):
        provider = self.make(status(200, b"nope"), status(200, b"nope"), max_retries=1)
        with self.assertRaisesRegex(ProviderError, "not valid JSON"):
            provider.fetch_markets(1)

    # ---- errors that retrying cannot fix ----
    def test_a_rejected_key_stops_immediately_with_a_clear_message(self):
        provider = self.make(status(401))
        with self.assertRaisesRegex(ProviderAuthError, "CIO_COINGECKO_API_KEY"):
            provider.fetch_markets(1)
        self.assertEqual(provider.calls_made, 1)
        self.assertEqual(self.clock.sleeps, [])

    def test_other_client_errors_are_not_retried(self):
        for code in (400, 403, 404):
            with self.subTest(code=code):
                provider = self.make(status(code, b'{"error":"nope"}'))
                with self.assertRaisesRegex(ProviderError, f"HTTP {code}"):
                    provider.fetch_markets(1)
                self.assertEqual(provider.calls_made, 1)

    # ---- secrets ----
    def test_keys_are_hidden_even_if_an_error_message_contains_them(self):
        settings = load_settings(env={"CIO_LOG_DIR": str(self.tmp_path / "logs"), "CIO_COINGECKO_API_KEY": KEY})
        with contextlib.redirect_stderr(io.StringIO()):
            logger = setup_logging(settings)
        provider = self.make(TransportError(f"failed for {KEY}"), ok([]))
        provider.fetch_markets(1)
        for handler in logger.handlers:
            handler.flush()
        text = (self.tmp_path / "logs" / "cio.log").read_text(encoding="utf-8")
        self.assertIn("network problem", text)
        self.assertNotIn(KEY, text)
        self.assertIn("***", text)

    def test_calls_per_minute_must_be_positive(self):
        with self.assertRaises(ValueError):
            CoinGeckoProvider(Secret(KEY), calls_per_minute=0)
