"""Tests for settings loading (cio.core.config)."""

from __future__ import annotations

import os
from pathlib import Path

from cio.core.config import Secret, load_settings
from cio.core.exceptions import ConfigError
from helpers import IsolatedTestCase

SECRET = "super-secret-key-123456"


class DefaultsAndOverrides(IsolatedTestCase):
    def test_defaults_are_safe(self):
        settings = load_settings(env={})
        self.assertEqual(settings.data_mode, "mock")
        self.assertEqual(settings.env, "development")
        self.assertEqual(settings.log_level, "INFO")
        self.assertIsNone(settings.coingecko_api_key)

    def test_environment_values_override_defaults(self):
        settings = load_settings(env={"CIO_LOG_LEVEL": "debug", "CIO_DATA_DIR": "somewhere"})
        self.assertEqual(settings.log_level, "DEBUG")  # letter case does not matter
        self.assertEqual(settings.data_dir, Path("somewhere"))

    def test_empty_values_count_as_not_set(self):
        settings = load_settings(env={"CIO_COINGECKO_API_KEY": "   ", "CIO_LOG_LEVEL": ""})
        self.assertIsNone(settings.coingecko_api_key)
        self.assertEqual(settings.log_level, "INFO")

    def test_unrelated_environment_variables_are_ignored(self):
        settings = load_settings(env={"HOME": "/home/someone", "PATH": "/usr/bin"})
        self.assertEqual(settings.data_mode, "mock")


class Validation(IsolatedTestCase):
    def test_unknown_setting_is_rejected(self):
        with self.assertRaisesRegex(ConfigError, "CIO_LOG_LVL"):
            load_settings(env={"CIO_LOG_LVL": "DEBUG"})

    def test_value_outside_the_allowed_list_is_rejected(self):
        with self.assertRaisesRegex(ConfigError, "CIO_DATA_MODE"):
            load_settings(env={"CIO_DATA_MODE": "turbo"})

    def test_several_problems_are_reported_together(self):
        with self.assertRaises(ConfigError) as caught:
            load_settings(env={"CIO_DATA_MODE": "turbo", "CIO_ENV": "moon"})
        message = str(caught.exception)
        self.assertIn("CIO_DATA_MODE", message)
        self.assertIn("CIO_ENV", message)

    def test_live_mode_needs_an_api_key(self):
        with self.assertRaisesRegex(ConfigError, "CIO_COINGECKO_API_KEY"):
            load_settings(env={"CIO_DATA_MODE": "live"})

    def test_live_mode_with_a_key_is_accepted(self):
        settings = load_settings(env={"CIO_DATA_MODE": "live", "CIO_COINGECKO_API_KEY": SECRET})
        self.assertEqual(settings.data_mode, "live")

    def test_error_for_a_misspelled_name_does_not_reveal_its_value(self):
        with self.assertRaises(ConfigError) as caught:
            load_settings(env={"CIO_COINGEKO_API_KEY": SECRET})  # typo in the name
        self.assertNotIn(SECRET, str(caught.exception))


class Secrets(IsolatedTestCase):
    def test_secret_is_hidden_in_printouts(self):
        settings = load_settings(env={"CIO_COINGECKO_API_KEY": SECRET})
        for text in (repr(settings), str(settings), f"{settings.coingecko_api_key}"):
            self.assertNotIn(SECRET, text)
        self.assertIsInstance(settings.coingecko_api_key, Secret)

    def test_secret_can_be_revealed_on_purpose(self):
        settings = load_settings(env={"CIO_COINGECKO_API_KEY": SECRET})
        self.assertEqual(settings.coingecko_api_key.reveal(), SECRET)
        self.assertEqual(settings.secret_values, [SECRET])


class DotenvFile(IsolatedTestCase):
    def test_settings_are_read_from_a_dotenv_file(self):
        Path(".env").write_text("CIO_LOG_LEVEL=WARNING\n", encoding="utf-8")
        self.assertEqual(load_settings().log_level, "WARNING")

    def test_real_environment_beats_the_dotenv_file(self):
        Path(".env").write_text("CIO_LOG_LEVEL=WARNING\n", encoding="utf-8")
        self.set_env(CIO_LOG_LEVEL="ERROR")
        self.assertEqual(load_settings().log_level, "ERROR")

    def test_missing_dotenv_file_is_fine(self):
        self.assertEqual(load_settings().data_mode, "mock")

    def test_reading_a_dotenv_file_does_not_change_the_process_environment(self):
        Path(".env").write_text("CIO_LOG_LEVEL=WARNING\n", encoding="utf-8")
        load_settings()
        self.assertNotIn("CIO_LOG_LEVEL", os.environ)


class CallRate(IsolatedTestCase):
    def test_default_is_cautious(self):
        self.assertEqual(load_settings(env={}).coingecko_calls_per_minute, 30)

    def test_can_be_changed(self):
        self.assertEqual(load_settings(env={"CIO_COINGECKO_CALLS_PER_MINUTE": "60"}).coingecko_calls_per_minute, 60)

    def test_out_of_range_or_non_numeric_values_are_rejected(self):
        for bad in ("0", "101", "-5", "fast", "2.5"):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(ConfigError, "CIO_COINGECKO_CALLS_PER_MINUTE"):
                    load_settings(env={"CIO_COINGECKO_CALLS_PER_MINUTE": bad})
