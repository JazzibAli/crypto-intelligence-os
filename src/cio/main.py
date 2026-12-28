"""Command-line entry point.

Usage:
    cio check                 verify that your setup works
    cio ingest                fetch data (mock sample data unless CIO_DATA_MODE=live)
    cio status                how fresh is the stored data?
    cio top                   show the newest market snapshot
    cio screen                check every asset against simple, configurable rules
    cio report ASSET_ID       write a research report for one asset
    cio indicators ASSET_ID   moving averages, RSI, MACD and more for one asset
    cio tokenomics ASSET_ID   supply, dilution and the unlocks you entered
    cio unlock add|list|remove  keep a calendar of token unlocks you found
    cio dashboard             write HTML pages you open in a browser

``python -m cio <command>`` works the same way.
"""

from __future__ import annotations

import argparse
import logging
from datetime import date as date_type
import re
import sys
import webbrowser
from pathlib import Path

from cio import __version__
from cio.core.config import Settings, load_settings
from cio.core.exceptions import CIOError, ConfigError, DataNotFoundError, InputError
from cio.core.logging_setup import LOGGER_NAME, setup_logging
from cio.core.safety import LIVE_TRADING_ENABLED, ZERO_INVESTMENT_MODE
from cio.core.timeutil import utc_now
from cio.dashboard import build_dashboard
from cio.pipeline import run_ingest
from cio.providers.base import PER_PAGE_MAX, Provider
from cio.providers.coingecko import CoinGeckoProvider
from cio.providers.mock import MockProvider
from cio.formatting import banner
from cio import technical, tokenomics
from cio.report import build_asset_report
from cio.reporting import MONTHLY_CALL_LIMIT, format_report, format_screen, format_status, format_top
from cio.screener import OUTCOMES, ScreenConfig, screen_assets
from cio.storage import Database, safe_file_name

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


def build_provider(settings: Settings) -> Provider:
    """Mock mode gives made-up sample data. Live mode talks to CoinGecko."""
    if settings.data_mode == "mock":
        return MockProvider()
    if settings.coingecko_api_key is None:
        raise ConfigError("live mode needs CIO_COINGECKO_API_KEY in your .env file")
    return CoinGeckoProvider(
        settings.coingecko_api_key, calls_per_minute=settings.coingecko_calls_per_minute
    )


def data_root(settings: Settings) -> Path:
    """Mock and live data live in separate folders so they can never mix."""
    return settings.data_dir / settings.data_mode


def run_ingest_command(settings: Settings, args: argparse.Namespace) -> int:
    provider = build_provider(settings)
    root = data_root(settings)
    print(banner(settings.data_mode))
    print(f"Data folder: {root}")
    if not provider.is_mock:
        pages = -(-args.top // PER_PAGE_MAX)
        history = 0 if args.skip_history else (args.history_top or args.top)
        print(f"This run may use up to about {pages + history} API calls "
              f"(free plan: {MONTHLY_CALL_LIMIT:,} per month). Limit for this run: {args.max_calls}.")
        if history:
            minutes = history / settings.coingecko_calls_per_minute
            print(f"At {settings.coingecko_calls_per_minute} calls per minute the history part can take "
                  f"about {minutes:.0f} minute(s) on the first run.")
    print()
    report = run_ingest(
        provider, root, top=args.top, days=args.days, history_top=args.history_top,
        skip_history=args.skip_history, max_calls=args.max_calls,
        progress=lambda text: print(text, flush=True),
    )
    print()
    print(format_report(report))
    return 0 if report.status == "ok" else 1


def _amount(text: str) -> float:
    """A dollar amount such as 50000000, 50M, 1.5B or 250K."""
    match = re.fullmatch(r"\s*(\d*\.?\d+)\s*([kKmMbB]?)\s*", text)
    if not match:
        raise argparse.ArgumentTypeError(f"'{text}' is not an amount (examples: 50000000, 50M, 1.5B)")
    return float(match.group(1)) * {"": 1, "k": 1e3, "m": 1e6, "b": 1e9}[match.group(2).lower()]


def _screen_config(args: argparse.Namespace) -> ScreenConfig:
    return ScreenConfig(min_market_cap=args.min_market_cap, min_volume_24h=args.min_volume,
                        min_history_days=args.min_history_days)


def _add_screen_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--min-market-cap", type=_amount, default=50e6,
                        help="minimum market cap in dollars, e.g. 50M (default 50M)")
    parser.add_argument("--min-volume", type=_amount, default=1e6,
                        help="minimum 24-hour volume in dollars, e.g. 1M (default 1M)")
    parser.add_argument("--min-history-days", type=_bounded(1, 365), default=180,
                        help="minimum days of daily history (default 180)")


def run_screen_command(settings: Settings, args: argparse.Namespace) -> int:
    db = Database(data_root(settings) / "cio.sqlite3")
    config = _screen_config(args)
    results = screen_assets(db, config) if db.path.exists() else []
    print(format_screen(results, config, settings.data_mode, utc_now(), limit=args.limit, outcome=args.outcome))
    return 0


def run_report_command(settings: Settings, args: argparse.Namespace) -> int:
    db = Database(data_root(settings) / "cio.sqlite3")
    if not db.path.exists():
        raise DataNotFoundError("no data yet. Run: cio ingest")
    now = utc_now()
    text = build_asset_report(db, args.asset_id, _screen_config(args), settings.data_mode, now)
    print(text)
    if args.save:
        folder = data_root(settings) / "reports"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{safe_file_name(args.asset_id)}_{now:%Y%m%dT%H%M%SZ}.md"
        path.write_text(text, encoding="utf-8")
        print(f"Saved: {path}")
    return 0


def run_indicators_command(settings: Settings, args: argparse.Namespace) -> int:
    db = Database(data_root(settings) / "cio.sqlite3")
    if not db.path.exists():
        raise DataNotFoundError("no data yet. Run: cio ingest")
    with db.connect() as conn:
        rows = db.history_rows(conn, args.asset_id)
    if not rows:
        raise DataNotFoundError(f"no daily history for '{args.asset_id}'. Check the spelling (see `cio top`) or run `cio ingest`.")
    print(banner(settings.data_mode))
    print()
    print(f"Technical indicators for {args.asset_id}")
    print()
    print("\n".join(technical.describe(technical.analyze(rows))))
    return 0


def _snapshot_for(db: Database, asset_id: str):
    if not db.path.exists():
        raise DataNotFoundError("no data yet. Run: cio ingest")
    with db.connect() as conn:
        row = db.latest_snapshot_for(conn, asset_id)
    if row is None:
        raise DataNotFoundError(f"no data for '{asset_id}'. Check the spelling (see `cio top`) or run `cio ingest`.")
    return row


def run_tokenomics_command(settings: Settings, args: argparse.Namespace) -> int:
    db = Database(data_root(settings) / "cio.sqlite3")
    row = _snapshot_for(db, args.asset_id)
    with db.connect() as conn:
        caps = db.history_market_caps(conn, args.asset_id)
        unlocks = db.list_unlocks(conn, args.asset_id)
    print(banner(settings.data_mode))
    print()
    print(f"Tokenomics for {args.asset_id}")
    print()
    print("\n".join(tokenomics.describe(row, caps, unlocks, utc_now().date())))
    return 0


def run_unlock_command(settings: Settings, args: argparse.Namespace) -> int:
    db = Database(data_root(settings) / "cio.sqlite3")
    now = utc_now()
    if args.unlock_action == "add":
        _snapshot_for(db, args.asset_id)  # the asset must exist in your data
        when = tokenomics.check_unlock_input(args.date, args.amount, args.source, now.date())
        note = args.note.strip() if args.note and args.note.strip() else None
        with db.connect() as conn:
            unlock_id = db.add_unlock(conn, args.asset_id, when, args.amount, args.source.strip(), note, now)
        print(f"Saved unlock #{unlock_id}: {args.asset_id} on {when}, {args.amount:,.0f} tokens.")
        print("It is recorded as user-entered and unverified. Remove it with: cio unlock remove " + str(unlock_id))
        return 0
    if args.unlock_action == "remove":
        with db.connect() as conn:
            removed = db.remove_unlock(conn, args.unlock_id)
        if not removed:
            raise DataNotFoundError(f"there is no unlock #{args.unlock_id}")
        print(f"Removed unlock #{args.unlock_id}.")
        return 0
    if not db.path.exists():
        print("No data yet. Run: cio ingest")
        return 0
    with db.connect() as conn:
        unlocks = db.list_unlocks(conn, args.asset_id)
    if not unlocks:
        print("No unlocks entered yet. Add one with: cio unlock add ASSET_ID --date 2026-12-31 --amount 5M --source https://...")
        return 0
    print(f"{'ID':>3}  {'Date':<11}{'Asset':<26}{'Tokens':>16}  Status / source")
    for u in unlocks:
        print(f"{u['id']:>3}  {u['unlock_date']:<11}{u['asset_id'][:25]:<26}{u['token_amount']:>16,.0f}  {u['status']}: {u['source_url']}"
              + (f" ({u['note']})" if u["note"] else ""))
    return 0


def run_dashboard_command(settings: Settings, args: argparse.Namespace) -> int:
    root = data_root(settings)
    out_dir = root / "dashboard"
    written = build_dashboard(Database(root / "cio.sqlite3"), _screen_config(args), settings.data_mode,
                              utc_now(), out_dir, asset_pages=args.asset_pages)
    index = (out_dir / "index.html").resolve()
    print(f"Dashboard written: {len(written)} page(s) in {out_dir}")
    print(f"Open this file in your browser: {index}")
    print(f"Or run: xdg-open '{index}'")
    if args.open:
        webbrowser.open(index.as_uri())
    return 0


def _date(text: str):
    try:
        return date_type.fromisoformat(text).isoformat()
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{text}' is not a date. Use the form 2026-12-31") from None


def _bounded(low: int, high: int):
    def parse(text: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"'{text}' is not a whole number") from None
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(f"must be between {low} and {high}")
        return value

    return parse


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cio",
        description="Crypto Intelligence OS: research and paper-trading toolkit. "
        "It never trades real money.",
    )
    parser.add_argument("--version", action="version", version=f"cio {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command")

    commands.add_parser("check", help="verify that your setup works")

    ingest = commands.add_parser(
        "ingest", help="fetch the top assets and their daily history (mock data unless CIO_DATA_MODE=live)"
    )
    ingest.add_argument("--top", type=_bounded(1, 1000), default=250, help="how many assets (default 250)")
    ingest.add_argument("--days", type=_bounded(2, 365), default=365,
                        help="days of history on the first run (default 365, the free-plan maximum)")
    ingest.add_argument("--history-top", type=_bounded(1, 1000), default=None,
                        help="fetch history only for the top N assets (default: all of --top)")
    ingest.add_argument("--skip-history", action="store_true", help="fetch only the market snapshot")
    ingest.add_argument("--max-calls", type=_bounded(1, 10_000), default=300,
                        help="stop after this many API calls in one run (default 300)")

    commands.add_parser("status", help="show how fresh the stored data is")

    top = commands.add_parser("top", help="show the newest market snapshot")
    top.add_argument("--n", type=_bounded(1, 250), default=10, help="how many rows (default 10)")

    screen = commands.add_parser("screen", help="check every asset against simple, configurable rules")
    _add_screen_options(screen)
    screen.add_argument("--limit", type=_bounded(1, 1000), default=25, help="rows to show (default 25)")
    screen.add_argument("--outcome", choices=("all",) + OUTCOMES, default="all", help="show only one outcome")

    tokenomics_cmd = commands.add_parser("tokenomics", help="supply, dilution and unlocks for one asset")
    tokenomics_cmd.add_argument("asset_id", help="the asset ID shown by `cio top`")

    unlock = commands.add_parser("unlock", help="keep a calendar of token unlocks you found (add, list, remove)")
    actions = unlock.add_subparsers(dest="unlock_action", metavar="action", required=True)
    add = actions.add_parser("add", help="record an unlock you found")
    add.add_argument("asset_id")
    add.add_argument("--date", required=True, type=_date, help="unlock date, for example 2026-12-31")
    add.add_argument("--amount", required=True, type=_amount, help="number of tokens, for example 5M")
    add.add_argument("--source", required=True, help="the web address where you found it (required; it is not opened)")
    add.add_argument("--note", default=None, help="a short note")
    listing = actions.add_parser("list", help="show the unlocks you entered")
    listing.add_argument("asset_id", nargs="?", default=None)
    remove = actions.add_parser("remove", help="delete an unlock entry")
    remove.add_argument("unlock_id", type=_bounded(1, 10**9))

    indicators = commands.add_parser("indicators", help="technical indicators for one asset")
    indicators.add_argument("asset_id", help="the asset ID shown by `cio top`")

    dashboard = commands.add_parser("dashboard", help="write the dashboard (HTML pages you open in a browser)")
    _add_screen_options(dashboard)
    dashboard.add_argument("--asset-pages", type=_bounded(1, 1000), default=100,
                           help="how many assets get their own page, largest first (default 100)")
    dashboard.add_argument("--open", action="store_true", help="open the dashboard in your browser")

    report = commands.add_parser("report", help="write a research report for one asset")
    report.add_argument("asset_id", help="the asset ID shown by `cio top`, for example mock-coin-001")
    _add_screen_options(report)
    report.add_argument("--save", action="store_true", help="also save the report as a Markdown file")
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

    try:
        if args.command == "check":
            return run_check(settings)
        if args.command == "ingest":
            return run_ingest_command(settings, args)
        if args.command == "status":
            print(format_status(Database(data_root(settings) / "cio.sqlite3"), settings.data_mode, utc_now()))
            return 0
        if args.command == "screen":
            return run_screen_command(settings, args)
        if args.command == "report":
            return run_report_command(settings, args)
        if args.command == "tokenomics":
            return run_tokenomics_command(settings, args)
        if args.command == "unlock":
            return run_unlock_command(settings, args)
        if args.command == "indicators":
            return run_indicators_command(settings, args)
        if args.command == "dashboard":
            return run_dashboard_command(settings, args)
        if args.command == "top":
            print(format_top(Database(data_root(settings) / "cio.sqlite3"), settings.data_mode, args.n, utc_now()))
            return 0
    except CIOError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    parser.print_help()
    return 0
