"""The dashboard: a folder of self-contained HTML pages made from the database.

Design choices
--------------
* No JavaScript, no external files, nothing downloaded. A page works offline and
  cannot run code. A Content-Security-Policy tag enforces this in the browser.
* Every piece of text is HTML-escaped, including names from the data provider.
* The pages are static: the freshness labels are measured when the pages were
  generated, and the footer says so. Run `cio dashboard` again to refresh.
* The pages are labelled MOCK or LIVE, show where the data came from, when it was
  collected, how fresh it is, and what is missing.
"""

from __future__ import annotations

import html
from datetime import datetime, timezone
from pathlib import Path

from cio import __version__, technical, tokenomics
from cio.charts import price_chart_svg
from cio.core.timeutil import parse_iso, to_iso
from cio.formatting import age, banner, money, percent, price
from cio.markdown_lite import to_html
from cio.report import build_asset_report
from cio.reporting import HISTORY_FRESH_DAYS, MARKETS_FRESH_FOR, MONTHLY_CALL_LIMIT
from cio.screener import ELIGIBLE, FAIL, FURTHER, PASS, REJECT, UNKNOWN, ScreenConfig, explain, screen_assets
from cio.storage import Database, safe_file_name

esc = html.escape

CSS = """
:root{--bg:#fff;--fg:#1a1a1a;--muted:#5a5a5a;--line:#d6d6d6;--card:#f5f5f5;--ok:#146c2e;--warn:#8a5a00;--bad:#a4161a;
--mockfg:#7a3e00;--mockbg:#fff1dc;--link:#0b5cad}
@media (prefers-color-scheme: dark){:root{--bg:#14161a;--fg:#e8e8e8;--muted:#a3a3a3;--line:#35383e;--card:#1d2026;
--ok:#6fd28a;--warn:#f0c36a;--bad:#ff8a8d;--mockfg:#ffd18a;--mockbg:#3a2a12;--link:#7db8f5}}
*{box-sizing:border-box}
body{font:16px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;margin:0;background:var(--bg);color:var(--fg)}
main{max-width:1040px;margin:0 auto;padding:1rem}
a{color:var(--link)} h1{font-size:1.6rem;margin:.4rem 0} h2{font-size:1.2rem;margin:1.6rem 0 .5rem}
.muted{color:var(--muted)} .small{font-size:.85rem}
.banner{padding:.6rem .8rem;border-radius:6px;border:1px solid var(--line);background:var(--card);margin:.6rem 0}
.banner.mock{background:var(--mockbg);color:var(--mockfg);border-color:var(--mockfg);font-weight:600}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:.6rem;margin:.6rem 0}
.card{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:.6rem .8rem}
.card .label{color:var(--muted);font-size:.85rem} .card .value{font-size:1.25rem;font-weight:600}
.card .value .small{font-size:.85rem;font-weight:400}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{border-bottom:1px solid var(--line);padding:.35rem .5rem;text-align:left;vertical-align:top}
th{color:var(--muted);font-weight:600} td.num,th.num{text-align:right;white-space:nowrap}
.chip{display:inline-block;border:1px solid currentColor;border-radius:1em;padding:0 .55em;font-size:.82rem;white-space:nowrap}
.chip.ok{color:var(--ok)} .chip.warn{color:var(--warn)} .chip.bad{color:var(--bad)} .chip.mock{color:var(--mockfg)}
.bar{background:var(--line);border-radius:3px;height:.55rem;min-width:70px} .bar span{display:block;height:100%;background:var(--link);border-radius:3px}
.chart{width:100%;height:auto;color:var(--link);background:var(--card);border:1px solid var(--line);border-radius:6px}
.axis{font:11px system-ui,sans-serif;fill:var(--muted)}
code{background:var(--card);padding:0 .25em;border-radius:3px;font-size:.9em}
footer{margin:2rem 0 1rem;color:var(--muted);font-size:.85rem;border-top:1px solid var(--line);padding-top:.6rem}
details{margin:.4rem 0}
"""

OUTCOME_CHIP = {
    REJECT: ("reject", "bad"),
    FURTHER: ("further research", "warn"),
    ELIGIBLE: ("eligible for human consideration", "ok"),
}
QUALITY_CHIP = {"ok": "ok", "flagged": "warn", "stale": "bad"}


def _chip(text: str, kind: str) -> str:
    return f"<span class='chip {kind}'>{esc(text)}</span>"


def _outcome_chip(outcome: str) -> str:
    text, kind = OUTCOME_CHIP[outcome]
    return _chip(text, kind)


def _page(title: str, body: str) -> str:
    return (
        "<!doctype html>\n<html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        "<meta http-equiv='Content-Security-Policy' content=\"default-src 'none'; style-src 'unsafe-inline'\">"
        f"<title>{esc(title)}</title><style>{CSS}</style></head>\n<body><main>\n{body}\n</main></body></html>\n"
    )


def _footer(mode: str, now: datetime) -> str:
    attribution = ("" if mode == "mock" else
                   " <a href='https://www.coingecko.com'>Data provided by CoinGecko</a>.")
    return (
        f"<footer>Generated {to_iso(now)} by cio {esc(__version__)}. This page is static: ages and FRESH/STALE labels "
        "are measured at that moment. Run <code>cio dashboard</code> again to refresh. "
        "Data is provider-reported and not independently verified. This is not investment advice."
        f"{attribution}</footer>"
    )


def _card(label: str, value: str) -> str:
    return f"<div class='card'><div class='label'>{esc(label)}</div><div class='value'>{value}</div></div>"


def _table(headers: list[tuple[str, bool]], rows: list[list[str]]) -> str:
    head = "".join(f"<th{' class=num' if numeric else ''}>{esc(text)}</th>" for text, numeric in headers)
    body = "".join(
        "<tr>" + "".join(f"<td{' class=num' if headers[i][1] else ''}>{cell}</td>" for i, cell in enumerate(row)) + "</tr>"
        for row in rows
    )
    return f"<div class='scroll'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>"


def _empty_index(mode: str, now: datetime) -> str:
    body = (
        "<h1>Crypto Intelligence OS</h1>"
        f"<div class='banner {esc(mode)}'>{esc(banner(mode))}</div>"
        "<h2>No data yet</h2><p>There is nothing to show. Run <code>cio ingest</code>, then "
        "<code>cio dashboard</code> again.</p>" + _footer(mode, now)
    )
    return _page("Crypto Intelligence OS", body)


def _freshness(run, snapshots, history, now: datetime) -> str:
    cards = []
    newest = parse_iso(snapshots["newest"])
    if newest is None:
        cards.append(_card("Market snapshot", _chip("none", "bad")))
    else:
        fresh = now - newest <= MARKETS_FRESH_FOR
        cards.append(_card("Market snapshot",
                           f"{_chip('FRESH' if fresh else 'STALE', 'ok' if fresh else 'bad')}"
                           f"<div class='small muted'>collected {esc(snapshots['newest'])} ({esc(age(now - newest))} before this page was made)</div>"))
    if not history["rows"]:
        cards.append(_card("Daily history", _chip("none collected", "warn")))
    else:
        newest_day = datetime.fromisoformat(history["newest"]).date()
        fresh = (now.date() - newest_day).days <= HISTORY_FRESH_DAYS
        cards.append(_card("Daily history",
                           f"{_chip('FRESH' if fresh else 'STALE', 'ok' if fresh else 'bad')}"
                           f"<div class='small muted'>{history['assets']} assets, {history['rows']:,} rows, "
                           f"{esc(history['oldest'])} to {esc(history['newest'])}</div>"))
    status_kind = {"ok": "ok", "partial": "warn", "failed": "bad"}.get(run["status"], "warn")
    cards.append(_card("Last run", f"{_chip(run['status'], status_kind)}"
                                   f"<div class='small muted'>{esc(run['run_id'])}</div>"))
    cards.append(_card("Source", f"{esc(run['provider'])}"
                                 f"<div class='small muted'>{'made-up sample data' if run['is_mock'] else 'provider-reported, not independently verified'}</div>"))
    return "<div class='cards'>" + "".join(cards) + "</div>"


def _breadth(b: dict) -> str:
    def share(count: int, total: int) -> str:
        return f"{count} of {total} ({count / total:.0%})" if total else "n/a (not enough history)"

    return (
        "<div class='cards'>"
        + _card("Above their 50-day average", esc(share(b["above_sma50"], b["with_sma50"])))
        + _card("Above their 200-day average", esc(share(b["above_sma200"], b["with_sma200"])))
        + _card("RSI over 70 / under 30", esc(f"{b['overbought']} / {b['oversold']} of {b['with_rsi']}" if b["with_rsi"] else "n/a"))
        + "</div><p class='small muted'>Breadth counts how many assets are above their averages. It describes the past and is not a "
          "prediction. Only assets with enough unbroken daily history are counted (50 days for the 50-day average, 200 for the 200-day).</p>"
    )


def _index(db: Database, config: ScreenConfig, mode: str, now: datetime, asset_ids: set[str]) -> str:
    with db.connect() as conn:
        run = db.latest_run(conn)
        if run is None:
            return _empty_index(mode, now)
        rows = db.latest_snapshots(conn, 100_000)
        snapshots = db.snapshot_stats(conn)
        history = db.history_stats(conn)
        problems = db.issue_codes(conn, run["run_id"])
        unlocks = db.list_unlocks(conn)
        calls = None if run["is_mock"] else db.calls_since(
            conn, run["provider"], datetime(now.year, now.month, 1, tzinfo=timezone.utc))
    results = screen_assets(db, config)

    def link(asset_id: str, label: str) -> str:
        if asset_id in asset_ids:
            return f"<a href='assets/{esc(safe_file_name(asset_id))}.html'>{esc(label)}</a>"
        return esc(label)

    parts = [
        "<h1>Crypto Intelligence OS</h1>",
        f"<div class='banner {esc(mode)}'>{esc(banner(mode))}</div>",
        "<h2>Data freshness</h2>",
        _freshness(run, snapshots, history, now),
    ]
    if calls is not None:
        parts.append(f"<p class='small muted'>API calls counted by cio this month: {calls:,} of {MONTHLY_CALL_LIMIT:,} "
                     "(free-plan limit; calls made by other programs are not counted).</p>")

    # ---- market overview ----
    caps = [r["market_cap"] for r in rows if r["market_cap"] is not None]
    volumes = [r["volume_24h"] for r in rows if r["volume_24h"] is not None]
    total_cap = sum(caps)
    parts += [
        "<h2>Market overview</h2>",
        "<div class='cards'>"
        + _card("Assets in the snapshot", f"{len(rows):,}")
        + _card("Market cap of these assets", esc(money(total_cap)) + (
            f"<div class='small muted'>{len(rows) - len(caps)} without a market cap left out</div>" if len(caps) < len(rows) else ""))
        + _card("24-hour volume of these assets", esc(money(sum(volumes))))
        + "</div>",
        "<p class='small muted'>These totals add up only the assets listed here. They are not the whole crypto market.</p>",
        "<h2>Market breadth</h2>",
        _breadth(technical.market_breadth(db)),
        "<h2>Largest assets</h2>",
    ]
    top_rows = []
    for row in rows[:10]:
        share = (row["market_cap"] / total_cap) if row["market_cap"] is not None and total_cap else None
        bar = (f"<div class='bar'><span style='width:{min(share * 100, 100):.1f}%'></span></div>"
               f"<span class='small muted'>{esc(percent(share, signed=False))}</span>") if share is not None else "n/a"
        top_rows.append([
            esc(str(row["market_cap_rank"] if row["market_cap_rank"] is not None else "-")),
            link(row["asset_id"], row["asset_id"]) + (f" <span class='muted small'>{esc(row['name'])}</span>" if row["name"] else ""),
            esc(price(row["price"])), esc(money(row["market_cap"])), esc(money(row["volume_24h"])), bar,
            _chip(row["quality_status"], QUALITY_CHIP.get(row["quality_status"], "warn")),
        ])
    parts.append(_table([("Rank", True), ("Asset", False), ("Price", True), ("Market cap", True),
                         ("24h volume", True), ("Share of listed", False), ("Data quality", False)], top_rows))

    # ---- screener ----
    counts = {o: sum(1 for r in results if r.outcome == o) for o in (REJECT, FURTHER, ELIGIBLE)}
    parts += [
        "<h2>Screener</h2>",
        f"<p>Experimental thresholds (<strong>not investment rules</strong>): market cap at least {esc(money(config.min_market_cap))}, "
        f"24-hour volume at least {esc(money(config.min_volume_24h))}, at least {config.min_history_days} days of history, "
        "fresh data with a usable price. Change them with <code>cio dashboard --min-market-cap 100M</code> and similar options.</p>",
        "<p class='small muted'>Not checked yet because no data source exists: contract verified and audited, holder "
        "concentration, listing on at least two reputable exchanges. Until they have data, nothing can be &ldquo;eligible&rdquo;, "
        "and &ldquo;eligible&rdquo; would never mean &ldquo;buy&rdquo;.</p>",
        "<div class='cards'>"
        + _card("Reject", str(counts[REJECT])) + _card("Further research", str(counts[FURTHER]))
        + _card("Eligible for human consideration", str(counts[ELIGIBLE])) + "</div>",
    ]
    screen_rows = []
    for result in results:
        passed, failed, unknown = (len(result.with_status(s)) for s in (PASS, FAIL, UNKNOWN))
        screen_rows.append([
            esc(str(result.market_cap_rank if result.market_cap_rank is not None else "-")),
            link(result.asset_id, result.asset_id), _outcome_chip(result.outcome),
            f"{passed} pass, {failed} fail, {unknown} not evaluated", esc(explain(result)),
        ])
    parts.append(_table([("Rank", True), ("Asset", False), ("Outcome", False), ("Checks", False), ("Why", False)], screen_rows))

    # ---- token unlocks the user entered ----
    by_asset = {r["asset_id"]: r for r in rows}
    parts.append("<h2>Token unlocks you entered (next 90 days)</h2>")
    soon = tokenomics.upcoming(unlocks, now.date(), 90)
    if not soon:
        parts.append("<p>No unlocks entered for the next 90 days. That is <strong>not evidence that none exist</strong>. "
                     "Add what you find with <code>cio unlock add</code>.</p>")
    else:
        unlock_rows = []
        for unlock in soon:
            impact = tokenomics.unlock_impact(unlock, by_asset[unlock["asset_id"]]) if unlock["asset_id"] in by_asset else {}
            unlock_rows.append([
                esc(unlock["unlock_date"]), link(unlock["asset_id"], unlock["asset_id"]),
                esc(f"{unlock['token_amount']:,.0f}"),
                esc(percent(impact.get("share_of_circulating"), signed=False)),
                esc(money(impact.get("value"))), esc(percent(impact.get("share_of_market_cap"), signed=False)),
                _chip("unverified", "warn"),
                esc(unlock["source_url"]) + (f"<div class='small muted'>{esc(unlock['note'])}</div>" if unlock["note"] else ""),
            ])
        parts.append(_table([("Date", False), ("Asset", False), ("Tokens", True), ("Of circulating", True),
                             ("Value now", True), ("Of market cap", True), ("Status", False), ("Source", False)], unlock_rows))
    parts.append("<p class='small muted'>Entries are typed in by you and are unverified. Unlocked tokens are not necessarily "
                 "sold: the numbers show scale, not selling.</p>")

    # ---- data problems ----
    parts.append("<h2>Data problems in the last run</h2>")
    if problems:
        parts.append(_table([("Severity", False), ("Code", False), ("Count", True)],
                            [[esc(sev), f"<code>{esc(code)}</code>", str(n)] for sev, code, n in problems]))
        parts.append("<p class='small muted'>Flagged values are stored as missing, never guessed. Details are in the database and the log.</p>")
    else:
        parts.append("<p>No warnings or errors were recorded.</p>")

    parts.append(_footer(mode, now))
    return _page("Crypto Intelligence OS: overview", "\n".join(parts))


def _asset_page(db: Database, asset_id: str, config: ScreenConfig, mode: str, now: datetime, outcome: str | None) -> str:
    with db.connect() as conn:
        row = db.latest_snapshot_for(conn, asset_id)
        rows = db.history_rows(conn, asset_id)
    series = [(day, value) for day, value, _ in rows]
    overlays = []
    averages = technical.analyze(rows).overlays or {}
    for days, dash, word in ((50, "6 3", "Dashed"), (200, "2 3", "Dotted")):
        if averages.get(days):
            overlays.append((f"{days}-day average", averages[days], dash, word))
    legend = "".join(f" {word} line: {label}." for label, _, _, word in overlays)
    title = (row["name"] or asset_id) + (f" ({row['symbol'].upper()})" if row["symbol"] else "")
    report = build_asset_report(db, asset_id, config, mode, now)
    report_html = to_html(report[report.index("## 1."):])

    facts = ("<div class='cards'>"
             + _card("Price", esc(price(row["price"]))) + _card("Market cap", esc(money(row["market_cap"])))
             + _card("Rank", esc(str(row["market_cap_rank"] if row["market_cap_rank"] is not None else "n/a")))
             + _card("24-hour volume", esc(money(row["volume_24h"])))
             + _card("Screen outcome", _outcome_chip(outcome) if outcome else "n/a")
             + _card("Data quality", _chip(row["quality_status"], QUALITY_CHIP.get(row["quality_status"], "warn")))
             + "</div>")
    body = "\n".join([
        "<p><a href='../index.html'>&larr; Back to the overview</a></p>",
        f"<h1>{esc(title)}</h1>",
        f"<p class='muted'>Asset ID: <code>{esc(asset_id)}</code>. Snapshot collected {esc(row['collected_at'])}.</p>",
        f"<div class='banner {esc(mode)}'>{esc(banner(mode))}</div>",
        facts,
        "<h2>Daily price</h2>",
        price_chart_svg(series, label=f"{title} daily price", overlays=[(a, b, c) for a, b, c, _ in overlays]),
        f"<p class='small muted'>Solid line: daily price (the price at 00:00 UTC).{esc(legend)} Days with no data are left as gaps, not joined. Linear scale.</p>",
        report_html,
        _footer(mode, now),
    ])
    return _page(f"{title}: Crypto Intelligence OS", body)


def build_dashboard(db: Database, config: ScreenConfig, mode: str, now: datetime, out_dir: Path,
                    *, asset_pages: int = 100) -> list[Path]:
    """Write ``index.html`` and one page per asset (largest first). Returns the files written."""
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(exist_ok=True)
    for old in assets_dir.glob("*.html"):  # this folder belongs to the dashboard; drop pages from earlier runs
        old.unlink()

    written: list[Path] = []
    results = screen_assets(db, config) if db.path.exists() else []
    chosen = results[:asset_pages]
    outcomes = {r.asset_id: r.outcome for r in chosen}

    if db.path.exists():
        index_html = _index(db, config, mode, now, set(outcomes))
    else:
        index_html = _empty_index(mode, now)
    index_path = out_dir / "index.html"
    index_path.write_text(index_html, encoding="utf-8")
    written.append(index_path)

    for result in chosen:
        path = assets_dir / f"{safe_file_name(result.asset_id)}.html"
        path.write_text(_asset_page(db, result.asset_id, config, mode, now, outcomes[result.asset_id]), encoding="utf-8")
        written.append(path)
    return written
