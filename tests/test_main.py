"""Tests for the command line (cio.main)."""

from __future__ import annotations

from pathlib import Path
from unittest import mock

from cio import __version__
from cio.core.config import Secret, load_settings
from cio.main import build_provider
from cio.providers.coingecko import CoinGeckoProvider
from cio.providers.mock import MockProvider
from helpers import IsolatedTestCase, run_main

SECRET = "super-secret-key-123456"


class CheckCommand(IsolatedTestCase):
    def test_check_passes_with_default_settings(self):
        code, out, _ = run_main("check")
        self.assertEqual(code, 0)
        self.assertIn("All checks passed", out)
        self.assertIn("MOCK", out)
        self.assertIn("Live trading: DISABLED", out)

    def test_check_creates_the_data_and_log_folders(self):
        run_main("check")
        self.assertTrue(Path("data").is_dir())
        self.assertTrue(Path("logs", "cio.log").is_file())

    def test_check_never_prints_the_api_key(self):
        self.set_env(CIO_COINGECKO_API_KEY=SECRET)
        code, out, err = run_main("check")
        self.assertEqual(code, 0)
        self.assertNotIn(SECRET, out + err)
        self.assertIn("CoinGecko API key: set", out)

    def test_check_shows_live_mode_when_configured(self):
        self.set_env(CIO_DATA_MODE="live", CIO_COINGECKO_API_KEY=SECRET)
        _, out, _ = run_main("check")
        self.assertIn("LIVE", out)

    def test_check_reports_an_unwritable_data_folder(self):
        blocker = self.tmp_path / "blocker"
        blocker.write_text("I am a file, not a folder", encoding="utf-8")
        self.set_env(CIO_DATA_DIR=str(blocker / "data"))
        code, out, _ = run_main("check")
        self.assertEqual(code, 1)
        self.assertIn("[FAIL]", out)
        self.assertIn("check(s) failed", out)


class CommandLineBasics(IsolatedTestCase):
    def test_invalid_settings_give_a_clear_error_and_exit_code_2(self):
        self.set_env(CIO_DATA_MODE="turbo")
        code, _, err = run_main("check")
        self.assertEqual(code, 2)
        self.assertIn("CIO_DATA_MODE", err)

    def test_version_flag(self):
        code, out, _ = run_main("--version")
        self.assertEqual(code, 0)
        self.assertIn(__version__, out)

    def test_no_command_shows_help(self):
        code, out, _ = run_main()
        self.assertEqual(code, 0)
        self.assertIn("check", out)


class FakeLiveProvider(MockProvider):
    """Looks like the live provider but never touches the network."""

    name = "coingecko"
    is_mock = False


class DataCommands(IsolatedTestCase):
    def test_ingest_status_and_top_work_together_in_mock_mode(self):
        code, out, _ = run_main("ingest", "--top", "6", "--days", "10")
        self.assertEqual(code, 0)
        self.assertIn("MOCK DATA", out)
        self.assertIn("OK", out)
        self.assertTrue(Path("data", "mock", "cio.sqlite3").is_file())
        self.assertTrue(any(Path("data", "mock", "raw").rglob("*.json")))
        self.assertFalse(Path("data", "live").exists())  # mock and live never share a folder

        code, out, _ = run_main("status")
        self.assertEqual(code, 0)
        self.assertIn("6 assets", out)
        self.assertIn("[FRESH]", out)

        code, out, _ = run_main("top", "--n", "3")
        self.assertEqual(code, 0)
        self.assertEqual(sum("mock-coin-" in line for line in out.splitlines()), 3)

    def test_status_and_top_before_any_data_are_friendly(self):
        for command in ("status", "top"):
            with self.subTest(command):
                code, out, _ = run_main(command)
                self.assertEqual(code, 0)
                self.assertIn("No data yet", out)

    def test_a_second_ingest_reuses_the_history(self):
        run_main("ingest", "--top", "4", "--days", "10")
        _, out, _ = run_main("ingest", "--top", "4", "--days", "10")
        self.assertIn("4 already up to date", out)

    def test_live_mode_without_a_key_is_a_configuration_error(self):
        self.set_env(CIO_DATA_MODE="live")
        code, _, err = run_main("ingest")
        self.assertEqual(code, 2)
        self.assertIn("CIO_COINGECKO_API_KEY", err)

    def test_live_run_announces_its_call_budget_and_uses_the_live_folder(self):
        self.set_env(CIO_DATA_MODE="live", CIO_COINGECKO_API_KEY="CG-fake-key-for-tests-123456")
        with mock.patch("cio.main.build_provider", return_value=FakeLiveProvider()):
            code, out, _ = run_main("ingest", "--top", "5", "--days", "5")
        self.assertEqual(code, 0)
        self.assertIn("LIVE DATA", out)
        self.assertIn("up to about", out)
        self.assertIn("10,000 per month", out)
        self.assertTrue(Path("data", "live", "cio.sqlite3").is_file())
        self.assertFalse(Path("data", "mock").exists())

    def test_bad_numbers_on_the_command_line_are_rejected(self):
        for args in (("ingest", "--top", "0"), ("ingest", "--days", "1"), ("ingest", "--days", "400"),
                     ("ingest", "--top", "many"), ("top", "--n", "999")):
            with self.subTest(args=args):
                code, _, _ = run_main(*args)
                self.assertEqual(code, 2)

    def test_the_right_provider_is_chosen_for_each_mode(self):
        self.assertIsInstance(build_provider(load_settings(env={})), MockProvider)
        live = build_provider(load_settings(env={"CIO_DATA_MODE": "live", "CIO_COINGECKO_API_KEY": "CG-fake-key-123456"}))
        self.assertIsInstance(live, CoinGeckoProvider)
