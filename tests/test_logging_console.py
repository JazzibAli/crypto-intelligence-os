"""The console stays quiet by default; the log file records everything."""

from __future__ import annotations

import contextlib
import io
import logging

from cio.core.config import load_settings
from cio.core.logging_setup import setup_logging
from helpers import IsolatedTestCase


class ConsoleLogging(IsolatedTestCase):
    def start(self, **env):
        settings = load_settings(env={"CIO_LOG_DIR": str(self.tmp_path / "logs"), **env})
        with contextlib.redirect_stderr(io.StringIO()):
            logger = setup_logging(settings)
        console = next(h for h in logger.handlers if type(h) is logging.StreamHandler)
        console.setStream(io.StringIO())
        return logger, console

    def file_text(self):
        for handler in logging.getLogger("cio").handlers:
            handler.flush()
        return (self.tmp_path / "logs" / "cio.log").read_text(encoding="utf-8")

    def test_info_goes_to_the_file_but_not_the_console(self):
        logger, console = self.start()
        logger.info("routine message")
        logger.warning("trouble message")
        shown = console.stream.getvalue()
        self.assertNotIn("routine message", shown)
        self.assertIn("trouble message", shown)
        self.assertIn("routine message", self.file_text())

    def test_debug_level_shows_everything_on_the_console(self):
        logger, console = self.start(CIO_LOG_LEVEL="DEBUG")
        logger.debug("detail message")
        self.assertIn("detail message", console.stream.getvalue())
