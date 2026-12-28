"""Project-specific errors.

Catching ``CIOError`` catches every error this project raises on purpose,
without hiding genuine bugs (which raise ordinary Python errors).
"""


class CIOError(Exception):
    """Base class for all deliberate errors in this project."""


class ConfigError(CIOError):
    """The settings are malformed, unknown, or unsafe."""


class SafetyError(CIOError):
    """An action was blocked by a safety rule (for example, real-money trading)."""


class DataNotFoundError(CIOError):
    """The requested asset or data is not in the database."""


class InputError(CIOError):
    """Something you typed (a date, an amount, a link) cannot be accepted."""
