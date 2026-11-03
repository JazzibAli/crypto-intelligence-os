"""The ingestion pipeline: fetch -> save raw -> validate -> store.

One run does this:

1. Fetch the top assets by market cap and store a time-stamped market snapshot.
2. For each asset, fetch daily history (only the missing days after the first run).
3. Keep every raw response untouched on disk and record every data problem.

Re-running is safe: history is keyed by date, so dates are never duplicated,
and assets already up to date are skipped to save API calls.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from cio.core.timeutil import utc_now
from cio.providers.base import Provider, ProviderAuthError, ProviderError
from cio.records import Issue, MarketSnapshot
from cio.storage import Database, RawArchive
from cio.validation import validate_history, validate_markets

log = logging.getLogger("cio.pipeline")


@dataclass
class IngestReport:
    run_id: str
    provider: str
    is_mock: bool
    status: str  # "ok", "partial" or "failed"
    assets_requested: int
    snapshots_stored: int = 0
    history_ok: int = 0
    history_failed: int = 0
    history_current: int = 0  # already up to date, so no call was needed
    history_skipped: int = 0  # not attempted (call budget reached or run aborted)
    history_rows_stored: int = 0
    warnings: int = 0
    errors: int = 0
    stale_assets: int = 0
    api_calls: int = 0
    seconds: float = 0.0
    failed_assets: list[str] = field(default_factory=list)
    note: str | None = None


def run_ingest(
    provider: Provider,
    data_root: Path,
    *,
    top: int,
    days: int,
    history_top: int | None = None,
    skip_history: bool = False,
    max_calls: int = 300,
    clock: Callable[[], datetime] = utc_now,
    progress: Callable[[str], None] | None = None,
) -> IngestReport:
    started = clock()
    archive = RawArchive(data_root / "raw")
    db = Database(data_root / "cio.sqlite3")
    calls_before = provider.calls_made
    timer = time.monotonic()
    conn = db.open()

    # The run id is the start time plus the provider. If two runs start in the same
    # second, a counter keeps the ids (and raw folders) distinct.
    base_id = f"{started.astimezone(timezone.utc):%Y%m%dT%H%M%SZ}-{provider.name}"
    run_id, attempt = base_id, 1
    while db.run_exists(conn, run_id):
        attempt += 1
        run_id = f"{base_id}-{attempt}"
    report = IngestReport(run_id, provider.name, provider.is_mock, "running", top)

    def say(text: str) -> None:
        if progress:
            progress(text)

    def record(kind: str, issues: list[Issue], raw_file: str | None) -> None:
        for issue in issues:
            level = logging.DEBUG if issue.severity == "info" else logging.WARNING
            log.log(level, "%s %s %s: %s", kind, issue.asset_id or "-", issue.code, issue.message)
        db.add_issues(conn, run_id, provider.name, kind, issues, raw_file, clock())
        report.warnings += sum(1 for i in issues if i.severity == "warning")
        report.errors += sum(1 for i in issues if i.severity == "error")

    def finish(status: str) -> IngestReport:
        report.status = status
        report.api_calls = provider.calls_made - calls_before
        report.seconds = time.monotonic() - timer
        db.finish_run(
            conn, run_id, finished_at=clock(), status=status, api_calls=report.api_calls,
            snapshots=report.snapshots_stored, history_rows=report.history_rows_stored,
            history_ok=report.history_ok, history_failed=report.history_failed,
            history_current=report.history_current, history_skipped=report.history_skipped,
            note=report.note,
        )
        log.info("run %s finished: %s", run_id, status)
        return report

    try:
        db.start_run(conn, run_id, provider.name, provider.is_mock, started, top)
        log.info("run %s started (provider=%s, top=%d, days=%d)", run_id, provider.name, top, days)

        # ---- 1. market list ------------------------------------------------------
        say(f"Fetching the top {top} assets...")
        try:
            pages = provider.fetch_markets(top)
        except ProviderError as exc:
            report.note = f"could not fetch the market list: {exc}"
            log.error(report.note)
            return finish("failed")

        pairs: list[tuple[MarketSnapshot, str]] = []
        seen: set[str] = set()
        for page in pages:
            path = archive.save(run_id, page)
            relative = path.relative_to(data_root).as_posix()
            result = validate_markets(page, seen_ids=seen)
            record("markets", result.issues, relative)
            pairs.extend((snapshot, relative) for snapshot in result.records)

        pairs.sort(key=lambda pair: (pair[0].market_cap_rank is None, pair[0].market_cap_rank or 0))
        pairs = pairs[:top]
        if not pairs:
            report.note = "the market list contained no usable assets"
            return finish("failed")
        if len(pairs) < top:
            record("run", [Issue("warning", "fewer_assets_than_requested",
                                 f"asked for {top} assets but only {len(pairs)} were usable")], None)

        report.snapshots_stored = db.add_snapshots(conn, pairs, run_id)
        report.stale_assets = sum(1 for snapshot, _ in pairs if snapshot.quality_status == "stale")
        say(f"Stored {report.snapshots_stored} market snapshots.")

        # ---- 2. daily history ----------------------------------------------------
        aborted = False
        if not skip_history:
            targets = [snapshot.asset_id for snapshot, _ in pairs][: history_top or top]
            today = clock().astimezone(timezone.utc).date()
            for index, asset_id in enumerate(targets, start=1):
                if index % 10 == 0 or index == len(targets):
                    say(f"History {index}/{len(targets)}...")
                last = db.last_history_date(conn, provider.name, asset_id)
                if last is not None and last >= today:
                    report.history_current += 1
                    continue
                if provider.calls_made - calls_before >= max_calls:
                    report.history_skipped += 1
                    continue
                asset_days = days if last is None else max(2, min(days, (today - last).days + 2))
                try:
                    raw = provider.fetch_history(asset_id, asset_days)
                except ProviderAuthError as exc:
                    report.note = str(exc)
                    report.history_skipped += len(targets) - index + 1
                    aborted = True
                    log.error("stopping: %s", exc)
                    break
                except ProviderError as exc:
                    report.history_failed += 1
                    report.failed_assets.append(asset_id)
                    record("history", [Issue("error", "history_fetch_failed", str(exc), asset_id)], None)
                    continue

                path = archive.save(run_id, raw)
                relative = path.relative_to(data_root).as_posix()
                result = validate_history(raw, asset_id, requested_days=asset_days)
                record("history", result.issues, relative)
                if not result.records:
                    report.history_failed += 1
                    report.failed_assets.append(asset_id)
                    continue
                report.history_rows_stored += db.add_history(conn, result.records, run_id, relative)
                report.history_ok += 1

        if report.history_skipped and not aborted:
            report.note = f"stopped after reaching the limit of {max_calls} API calls for this run"
        if aborted:
            return finish("failed")
        if report.history_failed or report.history_skipped:
            return finish("partial")
        return finish("ok")
    except Exception as exc:  # an unexpected bug: leave a trace in the database, then re-raise
        report.note = f"unexpected error: {type(exc).__name__}"
        try:
            finish("failed")
        except Exception:  # the database itself may be the problem
            pass
        raise
    finally:
        conn.close()
