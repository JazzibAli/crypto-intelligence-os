"""Logging setup: UTC timestamps, console + rotating log file, secrets redacted."""

from __future__ import annotations

import logging
import time
from collections.abc import Iterable
from logging.handlers import RotatingFileHandler

from cio.core.config import Settings

LOGGER_NAME = "cio"
LOG_FORMAT = "%(asctime)sZ %(levelname)-8s %(name)s: %(message)s"
DATE_FORMAT = "%Y-%m-%dT%H:%M:%S"
MIN_SECRET_LENGTH = 8  # shorter strings would mangle ordinary text if redacted


class UTCFormatter(logging.Formatter):
    """Formats timestamps in UTC. The whole project uses UTC."""

    converter = time.gmtime


class SecretRedactingFilter(logging.Filter):
    """Replaces known secret values with *** in log messages and tracebacks."""

    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__()
        self._secrets = [s for s in secrets if len(s) >= MIN_SECRET_LENGTH]

    def redact(self, text: str) -> str:
        for secret in self._secrets:
            text = text.replace(secret, "***")
        return text

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:  # a malformed log call must never crash the program
            message = f"{record.msg} {record.args}"
        record.msg = self.redact(message)
        record.args = ()
        if record.exc_info and not record.exc_text:
            record.exc_text = logging.Formatter().formatException(record.exc_info)
        if record.exc_text:
            record.exc_text = self.redact(record.exc_text)
        return True


def setup_logging(settings: Settings) -> logging.Logger:
    """Configure the ``cio`` logger and return it. Safe to call more than once."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(settings.log_level)

    for old in list(logger.handlers):  # avoid duplicate lines if called twice
        logger.removeHandler(old)
        old.close()

    handlers: list[logging.Handler] = [logging.StreamHandler()]
    file_problem: OSError | None = None
    try:
        settings.log_dir.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                settings.log_dir / "cio.log",
                maxBytes=1_000_000,
                backupCount=3,
                encoding="utf-8",
            )
        )
    except OSError as exc:
        file_problem = exc

    # The console stays quiet (warnings and errors only) unless you ask for DEBUG;
    # the log file always records everything at the chosen level.
    if settings.log_level == "INFO":
        handlers[0].setLevel(logging.WARNING)
    formatter = UTCFormatter(LOG_FORMAT, datefmt=DATE_FORMAT)
    redactor = SecretRedactingFilter(settings.secret_values)
    for handler in handlers:
        handler.setFormatter(formatter)
        handler.addFilter(redactor)  # on handlers, so child loggers are covered too
        logger.addHandler(handler)

    if file_problem is not None:
        logger.warning(
            "Cannot write the log file in %s (%s). Logging to the console only.",
            settings.log_dir,
            file_problem,
        )
    return logger
