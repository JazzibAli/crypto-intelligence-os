"""Command-line entry point.

Usage:
    cio check              (after ``pip install -e .``)
    python -m cio check    (works from the project folder)
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from cio import __version__
from cio.core.config import Settings, load_settings
from cio.core.exceptions import ConfigError
from cio.core.logging_setup import LOGGER_NAME, setup_logging
from cio.core.safety import LIVE_TRADING_ENABLED, ZERO_INVESTMENT_MODE

MIN_PYTHON = (3, 10)

log = logging.getLogger(f"{LOGGER_NAME}.main")


def _folder_is_writable(folder: Path) -> bool:
    """Try to create the folder and write a small test file in it."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def run_check(settings: Settings) -> int:
    """Print an environment report. Returns 0 if everything is OK, otherwise 1."""
    failures = 0

    def say(tag: str, text: str) -> None:
        print(f"{tag:<7}{text}")

    def check(ok: bool, text: str) -> None:
        nonlocal failures
        if not ok:
            failures += 1
        say("[OK]" if ok else "[FAIL]", text)

    print("Crypto Intelligence OS - environment check")
    print()

    version = ".".join(str(part) for part in sys.version_info[:3])
    check(
        sys.version_info >= MIN_PYTHON,
        f"Python {version} ({MIN_PYTHON[0]}.{MIN_PYTHON[1]} or newer is needed)",
    )
    check(True, f"Settings loaded (environment: {settings.env}, log level: {settings.log_level})")

    if settings.data_mode == "mock":
        say("[INFO]", "Data mode: MOCK - built-in sample data only, never shown as real prices")
    else:
        say("[INFO]", "Data mode: LIVE - real provider data")

    check(_folder_is_writable(settings.data_dir), f"Data folder is writable: {settings.data_dir}")
    check(_folder_is_writable(settings.log_dir), f"Log folder is writable: {settings.log_dir}")

    key_text = "set" if settings.coingecko_api_key is not None else "not set (not needed until Phase 2)"
    say("[INFO]", f"CoinGecko API key: {key_text}")

    check(
        not LIVE_TRADING_ENABLED,
        "Live trading: DISABLED (no setting can enable it)"
        if not LIVE_TRADING_ENABLED
        else "Live trading is ENABLED - this must never be on in this project",
    )
    say("[INFO]", f"Zero-investment mode: {'ON' if ZERO_INVESTMENT_MODE else 'OFF'}")

    log.debug("environment check finished with %d failure(s)", failures)

    print()
    if failures:
        print(f"{failures} check(s) failed. See 'Troubleshooting' in README.md.")
        return 1
    print("All checks passed. The Phase 1 foundation is working.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cio",
        description="Crypto Intelligence OS: research and paper-trading toolkit. "
        "It never trades real money.",
    )
    parser.add_argument("--version", action="version", version=f"cio {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command")
    commands.add_parser("check", help="verify that your setup works")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command line. Returns the exit code (0 means success)."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"Configuration problem: {exc}", file=sys.stderr)
        print("Fix your .env file (compare it with .env.example) and try again.", file=sys.stderr)
        return 2

    setup_logging(settings)

    if args.command == "check":
        return run_check(settings)

    parser.print_help()
    return 0
