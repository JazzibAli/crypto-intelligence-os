"""Shared test helpers. Plain Python only: no extra packages needed."""

from __future__ import annotations

import contextlib
import io
import logging
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from cio.main import main


def reset_cio_logger() -> None:
    """Remove and close every handler on the 'cio' logger."""
    logger = logging.getLogger("cio")
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()


class IsolatedTestCase(unittest.TestCase):
    """Runs each test in an empty temporary folder with no CIO_ variables set.

    This keeps tests from touching your real .env file, data or logs.
    """

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp_path = Path(folder.name)

        previous_folder = Path.cwd()
        os.chdir(self.tmp_path)
        self.addCleanup(os.chdir, previous_folder)

        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("CIO_")}
        patcher = mock.patch.dict(os.environ, clean_env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

        self.addCleanup(reset_cio_logger)
        logging.getLogger("cio").addHandler(logging.NullHandler())  # keeps test output quiet

    def set_env(self, **values: str) -> None:
        """Set environment variables for the rest of this test."""
        patcher = mock.patch.dict(os.environ, values)
        patcher.start()
        self.addCleanup(patcher.stop)


def run_main(*args: str) -> tuple[int, str, str]:
    """Run the command line. Returns (exit code, text on stdout, text on stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(args))
        except SystemExit as exc:  # argparse exits this way for --version
            code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    return code, out.getvalue(), err.getvalue()
