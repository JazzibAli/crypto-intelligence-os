"""Tests for the command line (cio.main)."""

from __future__ import annotations

from pathlib import Path

from cio import __version__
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
