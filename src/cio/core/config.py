"""Settings loading and validation.

Settings come from environment variables that start with ``CIO_``. For
convenience they can live in a local ``.env`` file, which Git ignores.

Design rules
------------
* A typo such as ``CIO_LOG_LVL`` is an error, never silently ignored.
* Secrets are wrapped in ``Secret`` so they cannot leak into printouts or logs.
* An empty value means "not set".
* There is deliberately NO setting for live trading (see ``cio.core.safety``).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from cio.core.exceptions import ConfigError

ENV_PREFIX = "CIO_"

# Settings that must be one of a fixed list of values.
CHOICES: dict[str, tuple[str, ...]] = {
    "env": ("development", "test", "production"),
    "log_level": ("DEBUG", "INFO", "WARNING", "ERROR"),
    "data_mode": ("mock", "live"),
}
# Settings that accept free text.
FREE_TEXT: tuple[str, ...] = ("data_dir", "log_dir", "coingecko_api_key")
# Whole-number settings and their allowed range (low, high).
INT_RANGES: dict[str, tuple[int, int]] = {"coingecko_calls_per_minute": (1, 100)}


class Secret:
    """Holds a sensitive value and refuses to show it in printouts."""

    __slots__ = ("_value",)

    def __init__(self, value: str) -> None:
        self._value = value

    def reveal(self) -> str:
        """Return the real value. Use only where truly needed (e.g. an HTTP header)."""
        return self._value

    def __repr__(self) -> str:
        return "Secret('***')"


@dataclass(frozen=True)
class Settings:
    """All runtime settings for Crypto Intelligence OS."""

    env: str = "development"
    log_level: str = "INFO"
    # "mock" = built-in sample data (always labelled). "live" = real provider data.
    data_mode: str = "mock"
    data_dir: Path = Path("data")
    log_dir: Path = Path("logs")
    coingecko_api_key: Secret | None = None
    # How fast we call CoinGecko. Their free plan documents up to 100 per minute;
    # 30 is a deliberately cautious default.
    coingecko_calls_per_minute: int = 30

    @property
    def secret_values(self) -> list[str]:
        """Plain-text secrets. Used only to redact them from logs."""
        if self.coingecko_api_key is None:
            return []
        return [self.coingecko_api_key.reveal()]


def _read_raw_settings(
    env: Mapping[str, str] | None, dotenv_path: str | Path | None
) -> dict[str, str]:
    """Collect CIO_ variables as {lowercase name without prefix: value}."""
    if env is None:
        from_file = {
            key: value
            for key, value in dotenv_values(dotenv_path or ".env").items()
            if value is not None
        }
        env = {**from_file, **os.environ}  # the real environment wins over .env

    raw: dict[str, str] = {}
    for key, value in env.items():
        if key.startswith(ENV_PREFIX) and value.strip():
            raw[key[len(ENV_PREFIX):].lower()] = value.strip()
    return raw


def load_settings(
    env: Mapping[str, str] | None = None,
    dotenv_path: str | Path | None = None,
) -> Settings:
    """Build validated settings.

    Args:
        env: Variables to read. Normally left as None, which reads ``./.env``
            (if it exists) plus the real environment. Tests pass a dictionary
            so they never touch your real settings.
        dotenv_path: Optional path to a .env file instead of ``./.env``.

    Raises:
        ConfigError: if a value is not allowed or a CIO_ variable is unknown.
            Error messages name variables but never print secret values.
    """
    raw = _read_raw_settings(env, dotenv_path)
    problems: list[str] = []

    known = set(CHOICES) | set(FREE_TEXT) | set(INT_RANGES)
    for name in sorted(set(raw) - known):
        problems.append(
            f"{ENV_PREFIX}{name.upper()}: unknown setting "
            "(check the spelling against .env.example)"
        )

    values: dict[str, object] = {}
    for name, allowed in CHOICES.items():
        if name not in raw:
            continue
        value = raw[name].upper() if name == "log_level" else raw[name].lower()
        if value in allowed:
            values[name] = value
        else:
            problems.append(
                f"{ENV_PREFIX}{name.upper()}: '{raw[name]}' is not allowed "
                f"(choose one of: {', '.join(allowed)})"
            )

    for name, (low, high) in INT_RANGES.items():
        if name not in raw:
            continue
        try:
            number = int(raw[name])
        except ValueError:
            problems.append(f"{ENV_PREFIX}{name.upper()}: '{raw[name]}' is not a whole number")
            continue
        if low <= number <= high:
            values[name] = number
        else:
            problems.append(
                f"{ENV_PREFIX}{name.upper()}: {number} is outside the allowed range {low} to {high}"
            )

    for name in ("data_dir", "log_dir"):
        if name in raw:
            values[name] = Path(raw[name]).expanduser()
    if "coingecko_api_key" in raw:
        values["coingecko_api_key"] = Secret(raw["coingecko_api_key"])

    if values.get("data_mode") == "live" and "coingecko_api_key" not in values:
        problems.append(
            f"{ENV_PREFIX}DATA_MODE: 'live' needs {ENV_PREFIX}COINGECKO_API_KEY to be set"
        )

    if problems:
        raise ConfigError("; ".join(problems))
    return Settings(**values)
