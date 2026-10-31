"""Tests for logging (cio.core.logging_setup)."""

from __future__ import annotations

import contextlib
import io
import logging
import time
import unittest

from cio.core.config import load_settings
from cio.core.logging_setup import UTCFormatter, setup_logging
from helpers import IsolatedTestCase

SECRET = "super-secret-key-123456"


class LoggingTests(IsolatedTestCase):
    def start_logging(self, **env: str):
        settings = load_settings(env={"CIO_LOG_DIR": str(self.tmp_path / "logs"), **env})
        with contextlib.redirect_stderr(io.StringIO()):
            logger = setup_logging(settings)
        for handler in logger.handlers:
            if type(handler) is logging.StreamHandler:  # the console handler
                handler.setStream(io.StringIO())  # keeps the test output quiet
        return logger

    def read_log(self) -> str:
        for handler in logging.getLogger("cio").handlers:
            handler.flush()
        return (self.tmp_path / "logs" / "cio.log").read_text(encoding="utf-8")

    def test_messages_are_written_to_the_log_file(self):
        logger = self.start_logging()
        logger.info("hello from the test")
        self.assertRegex(
            self.read_log(),
            r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z INFO\s+cio: hello from the test",
        )

    def test_log_level_is_respected(self):
        logger = self.start_logging(CIO_LOG_LEVEL="WARNING")
        logger.info("quiet message")
        logger.warning("loud message")
        text = self.read_log()
        self.assertNotIn("quiet message", text)
        self.assertIn("loud message", text)

    def test_calling_setup_twice_does_not_duplicate_lines(self):
        self.start_logging()
        logger = self.start_logging()
        logger.info("only once")
        self.assertEqual(self.read_log().count("only once"), 1)

    def test_secrets_are_redacted_in_messages(self):
        logger = self.start_logging(CIO_COINGECKO_API_KEY=SECRET)
        logger.warning("calling provider with key %s", SECRET)
        text = self.read_log()
        self.assertNotIn(SECRET, text)
        self.assertIn("calling provider with key ***", text)

    def test_secrets_are_redacted_for_child_loggers(self):
        self.start_logging(CIO_COINGECKO_API_KEY=SECRET)
        logging.getLogger("cio.provider").warning("key=%s", SECRET)
        self.assertNotIn(SECRET, self.read_log())

    def test_secrets_are_redacted_in_tracebacks(self):
        logger = self.start_logging(CIO_COINGECKO_API_KEY=SECRET)
        try:
            raise RuntimeError(f"request failed for key {SECRET}")
        except RuntimeError:
            logger.exception("provider call failed")
        text = self.read_log()
        self.assertNotIn(SECRET, text)
        self.assertIn("RuntimeError", text)

    def test_a_malformed_log_call_does_not_crash(self):
        logger = self.start_logging(CIO_COINGECKO_API_KEY=SECRET)
        logger.info("needs two values: %s %s", "only one")
        self.assertIn("needs two values", self.read_log())

    def test_unwritable_log_folder_falls_back_to_the_console(self):
        blocker = self.tmp_path / "blocker"
        blocker.write_text("I am a file, not a folder", encoding="utf-8")
        settings = load_settings(env={"CIO_LOG_DIR": str(blocker / "logs")})
        with contextlib.redirect_stderr(io.StringIO()):
            logger = setup_logging(settings)  # must not raise
        self.assertEqual(len(logger.handlers), 1)  # console only


@unittest.skipUnless(hasattr(time, "tzset"), "needs a Unix-style system")
class TimestampTests(IsolatedTestCase):
    def test_timestamps_are_utc_even_when_the_computer_is_not(self):
        self.addCleanup(time.tzset)  # runs last: puts the real time zone back
        self.set_env(TZ="PKT-5")  # pretend the computer is 5 hours ahead of UTC
        time.tzset()
        record = logging.LogRecord("cio", logging.INFO, __file__, 1, "x", None, None)
        record.created = 0  # 1970-01-01 00:00:00 UTC
        formatter = UTCFormatter("%(asctime)sZ", datefmt="%Y-%m-%dT%H:%M:%S")
        self.assertEqual(formatter.format(record), "1970-01-01T00:00:00Z")
