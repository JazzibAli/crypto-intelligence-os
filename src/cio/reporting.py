"""Human-readable text for the command line: run reports, data status, top list."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from cio.core.timeutil import parse_iso
from cio.pipeline import IngestReport
from cio.storage import Database

MARKETS_FRESH_FOR = timedelta(hours=24)  # a snapshot older than this is shown as STALE
HISTORY_FRESH_DAYS = 2
MONTHLY_CALL_LIMIT = 10_000  # CoinGecko Demo plan (see docs/DECISIONS.md)


def banner(mode: str) -> str:
    if mode == "mock":
        return "MOCK DATA - made-up samples for testing. These are NOT real market prices."
    return ("LIVE DATA - as reported by CoinGecko, not independently verified. "
            "Data provided by CoinGecko (https://www.coingecko.com).")


def _age(delta: timedelta) -> str:
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 90:
        return f"{seconds} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    if seconds < 172800:
        return f"{round(seconds / 3600)} h"
    return f"{seconds // 86400} d"


def _money(value: float | None) -> str:
    if value is None:
        return "n/a"
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(value) >= limit:
            return f"${value / limit:,.2f}{suffix}"
    return f"${value:,.0f}"


def _price(value: float | None) -> str:
    if value is None:
        return "n/a"
    if value >= 1:
        return f"${value:,.2f}"
    return "$" + (format(value, ".8f").rstrip("0").rstrip(".") or "0")


def format_report(report: IngestReport) -> str:
    kind = "MOCK" if report.is_mock else "LIVE"
    lines = [
        f"Run {report.run_id} ({kind}): {report.status.upper()}",
        f"  Market snapshots stored: {report.snapshots_stored} (asked for {report.assets_requested})",
        f"  History: {report.history_ok} fetched, {report.history_current} already up to date, "
        f"{report.history_failed} failed, {report.history_skipped} not attempted "
        f"({report.history_rows_stored} daily rows stored)",
        f"  Data problems: {report.warnings} warning(s), {report.errors} error(s)"
        + (f", {report.stale_assets} stale asset(s)" if report.stale_assets else ""),
        f"  API calls used: {report.api_calls}   time: {report.seconds:.0f} s",
    ]
    if report.failed_assets:
        shown = ", ".join(report.failed_assets[:10])
        more = "" if len(report.failed_assets) <= 10 else f" and {len(report.failed_assets) - 10} more"
        lines.append(f"  Failed assets: {shown}{more}")
    if report.note:
        lines.append(f"  Note: {report.note}")
    lines.append("  Details: run `cio status`; every raw response is kept under the data folder.")
    return "\n".join(lines)


def format_status(db: Database, mode: str, now: datetime) -> str:
    lines = ["Crypto Intelligence OS - data status", banner(mode), ""]
    if not db.path.exists():
        lines.append("No data yet. Run: cio ingest")
        return "\n".join(lines)

    with db.connect() as conn:
        run = db.latest_run(conn)
        if run is None:
            lines.append("The database is empty. Run: cio ingest")
            return "\n".join(lines)
        snapshots = db.snapshot_stats(conn)
        history = db.history_stats(conn)
        issues = db.issue_counts(conn, run["run_id"])
        month_start = datetime(now.year, now.month, 1, tzinfo=timezone.utc)
        calls = db.calls_since(conn, run["provider"], month_start)

    lines.append(f"Database: {db.path}")
    finished = parse_iso(run["finished_at"]) if run["finished_at"] else None
    when = f"finished {run['finished_at']} ({_age(now - finished)} ago)" if finished else "did not finish"
    lines.append(f"Last run: {run['run_id']}  status: {run['status']}  {when}")
    if run["note"]:
        lines.append(f"  Note: {run['note']}")
    lines.append(f"  Problems in that run: {issues.get('warning', 0)} warning(s), {issues.get('error', 0)} error(s)")

    newest = parse_iso(snapshots["newest"])
    if newest is None:
        lines.append("Market snapshots: none")
    else:
        age = now - newest
        label = "FRESH" if age <= MARKETS_FRESH_FOR else "STALE"
        lines.append(f"Market snapshots: {snapshots['assets']} assets, newest {snapshots['newest']} "
                     f"({_age(age)} ago)  [{label}]")

    if not history["rows"]:
        lines.append("Daily history: none")
    else:
        newest_day = datetime.fromisoformat(history["newest"]).date()
        behind = (now.date() - newest_day).days
        label = "FRESH" if behind <= HISTORY_FRESH_DAYS else "STALE"
        lines.append(f"Daily history: {history['assets']} assets, {history['rows']:,} rows, "
                     f"{history['oldest']} to {history['newest']}  [{label}]")

    if not run["is_mock"]:
        lines.append(f"API calls counted by cio this month: {calls:,} of {MONTHLY_CALL_LIMIT:,} "
                     "(free-plan limit; calls made by other programs are not counted)")
    return "\n".join(lines)


def format_top(db: Database, mode: str, count: int, now: datetime) -> str:
    lines = [banner(mode), ""]
    if not db.path.exists():
        lines.append("No data yet. Run: cio ingest")
        return "\n".join(lines)
    with db.connect() as conn:
        rows = db.latest_snapshots(conn, count)
    if not rows:
        lines.append("No market snapshots yet. Run: cio ingest")
        return "\n".join(lines)

    collected = parse_iso(rows[0]["collected_at"])
    age = f" ({_age(now - collected)} ago)" if collected else ""
    lines.append(f"Snapshot collected {rows[0]['collected_at']}{age}. Values are provider-reported.")
    lines.append("")
    lines.append(f"{'Rank':>4}  {'Asset ID':<28}{'Price':>16}{'Market cap':>14}{'24h volume':>14}  Quality")
    for row in rows:
        rank = row["market_cap_rank"] if row["market_cap_rank"] is not None else "-"
        lines.append(
            f"{rank:>4}  {row['asset_id'][:27]:<28}{_price(row['price']):>16}"
            f"{_money(row['market_cap']):>14}{_money(row['volume_24h']):>14}  {row['quality_status']}"
        )
    lines.append("")
    lines.append("Quality: ok = no problems found; flagged = something was missing or odd; "
                 "stale = provider data is old.")
    return "\n".join(lines)
