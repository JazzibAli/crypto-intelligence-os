"""The asset research report (Markdown).

It follows the project's standard 20-section structure. A section that cannot be
written from the data we have says so and names what is missing. Nothing is
filled in to make the report look complete, and no score or recommendation is invented.
"""

from __future__ import annotations

from datetime import datetime

from cio import __version__, analytics, technical
from cio.core.exceptions import DataNotFoundError
from cio.core.timeutil import parse_iso, to_iso
from cio.formatting import age, banner, money, percent, price
from cio.screener import (
    ELIGIBLE, FAIL, FURTHER, PASS, REJECT, UNKNOWN, ScreenConfig, decide, evaluate,
)
from cio.storage import Database

OUTCOME_WORDS = {
    REJECT: "reject (a check failed)",
    FURTHER: "further research required",
    ELIGIBLE: "eligible for human consideration",
}
STATUS_WORDS = {PASS: "pass", FAIL: "FAIL", UNKNOWN: "not evaluated"}


def _missing(needs: str) -> list[str]:
    return [f"_Not available yet. Needs: {needs}._"]


def _supply(value: float | None) -> str:
    return "n/a" if value is None else f"{value:,.0f}"


def build_asset_report(db: Database, asset_id: str, config: ScreenConfig, mode: str, now: datetime) -> str:
    with db.connect() as conn:
        row = db.latest_snapshot_for(conn, asset_id)
        if row is None:
            raise DataNotFoundError(
                f"no data for '{asset_id}'. Check the spelling (see `cio top`) or run `cio ingest`."
            )
        rows = db.history_rows(conn, asset_id)
        issues = db.issue_summary(conn, asset_id)
        history_files = db.history_raw_files(conn, asset_id)

    series = [(day, value) for day, value, _ in rows]
    history = ({"days": len(series), "first": series[0][0], "last": series[-1][0]} if series else None)
    criteria = evaluate(row, history, config)
    outcome = decide(criteria)
    collected = parse_iso(row["collected_at"])
    sections: list[tuple[str, list[str]]] = []

    # 1. Executive summary
    counts = {s: sum(1 for c in criteria if c.status == s) for s in (PASS, FAIL, UNKNOWN)}
    summary = [
        f"- Asset: `{asset_id}`" + (f", rank {row['market_cap_rank']}" if row["market_cap_rank"] else ""),
        f"- Newest snapshot: collected {row['collected_at']}" + (f" ({age(now - collected)} ago)" if collected else "")
        + ", as reported by the data provider",
        f"- Screen outcome: **{OUTCOME_WORDS[outcome]}** ({counts[PASS]} passed, {counts[FAIL]} failed, "
        f"{counts[UNKNOWN]} not evaluated)",
        "- Most sections below are not available yet. A screen result is not a recommendation.",
        "",
        "| Check | Result | Detail |",
        "|---|---|---|",
    ]
    summary += [f"| {c.label} | {STATUS_WORDS[c.status]} | {c.reason} |" for c in criteria]
    summary += ["", f"Thresholds are experimental starting points, not investment rules: market cap at least "
                    f"{money(config.min_market_cap)}, 24-hour volume at least {money(config.min_volume_24h)}, "
                    f"at least {config.min_history_days} days of history."]
    sections.append(("1. Executive summary", summary))

    sections.append(("2. Project fundamentals", _missing("project, team and adoption research (Phase 4)")))

    # 3. Market analysis
    market = [
        f"- Price: {price(row['price'])}",
        f"- Market cap: {money(row['market_cap'])}",
        f"- 24-hour trading volume: {money(row['volume_24h'])}",
    ]
    if row["volume_24h"] is not None and row["market_cap"]:
        market.append(f"- Volume as a share of market cap: {percent(row['volume_24h'] / row['market_cap'], signed=False)} "
                      "(a rough liquidity indicator)")
    market.append("- All values are provider-reported and were not independently verified.")
    sections.append(("3. Market analysis", market))

    sections.append(("4. Technical analysis", technical.describe(technical.analyze(rows))))
    sections.append(("5. On-chain intelligence", _missing("blockchain data (Phase 4)")))

    # 6. Tokenomics
    tokenomics = [
        f"- Circulating supply: {_supply(row['circulating_supply'])}",
        f"- Total supply: {_supply(row['total_supply'])}",
        f"- Maximum supply: {_supply(row['max_supply'])}",
        f"- Fully diluted valuation (FDV): {money(row['fully_diluted_valuation'])}",
    ]
    circulating, total, maximum = row["circulating_supply"], row["total_supply"], row["max_supply"]
    if circulating and total:
        tokenomics.append(f"- Circulating / total supply: {percent(circulating / total, signed=False)}")
    if circulating and maximum:
        tokenomics.append(f"- Circulating / maximum supply: {percent(circulating / maximum, signed=False)}")
    if row["fully_diluted_valuation"] and row["market_cap"]:
        ratio = row["fully_diluted_valuation"] / row["market_cap"]
        tokenomics.append(f"- FDV is {ratio:.2f}x the market cap. A ratio above 1 means some tokens are not "
                          "circulating yet, which can mean future dilution. It is an indicator, not proof.")
    tokenomics.append("- Unlock schedules, vesting and insider allocations: not available (needs token-unlock data, Phase 4).")
    sections.append(("6. Tokenomics", tokenomics))

    sections.append(("7. Macroeconomic environment", _missing("macroeconomic data (Phase 4)")))
    sections.append(("8. News and sentiment", _missing("verified news sources (Phase 4)")))
    sections.append(("9. Competition and valuation", _missing("peer comparison and fundamental valuation (Phase 4)")))
    sections.append(("10. Security assessment", [
        "_Not assessed. No security checks have been done (Phase 5). The absence of findings here is NOT evidence of safety._"]))

    # 12 is computed first because 11 refers to it
    performance: list[str]
    if len(series) < 2:
        performance = ["_Not available: no daily history has been collected for this asset. Run `cio ingest`._"]
    else:
        gaps = analytics.missing_days(series)
        performance = [f"- Coverage: {len(series)} daily points, {series[0][0]} to {series[-1][0]}, "
                       f"{gaps} missing day(s). Each point is the price at 00:00 UTC."]
        performance.append("- Price change over a period (exact start day required, otherwise n/a):")
        for days in (30, 90, 180, 365):
            performance.append(f"  - {days} days: {percent(analytics.period_return(series, days))}")
        drawdown = analytics.max_drawdown(series)
        if drawdown and drawdown[0] < 0:
            performance.append(f"- Largest fall from a peak: {percent(drawdown[0])} "
                               f"(peak {drawdown[1]}, low {drawdown[2]})")
        else:
            performance.append("- Largest fall from a peak: none (the price never fell below an earlier high)")
        logs = analytics.log_returns(series)
        vol = analytics.volatility(logs)
        if vol:
            performance.append(f"- Volatility: {vol[0] * 100:.2f}% per day, about {vol[1] * 100:.0f}% a year "
                               f"(from {len(logs)} daily returns)")
        else:
            performance.append(f"- Volatility: n/a (needs at least 20 daily returns; have {len(logs)})")
        extremes = analytics.best_and_worst_day(series)
        if extremes:
            (best_day, best), (worst_day, worst) = extremes
            performance.append(f"- Best day: {percent(best)} on {best_day}. Worst day: {percent(worst)} on {worst_day}.")
        performance += [
            "",
            "How these are calculated: period change = price on the last day / price N days earlier - 1. "
            "Largest fall = lowest value of price / highest price so far - 1. Volatility = standard deviation of "
            "daily log returns ln(price today / price yesterday), times sqrt(365) for a year.",
            "",
            "Limits: the free data plan returns at most one year. The assets are today's top assets, which biases "
            "results upward (survivorship bias). Past performance says nothing certain about the future.",
        ]

    sections.append(("11. Risk assessment", [
        "- Market-risk indicators computed from history (volatility, largest fall) are in section 12.",
        "- Liquidity indicator: see the volume share in section 3.",
        "- Not assessed: smart-contract, custody, exchange, regulatory, token-unlock, governance and model risks, "
        "and stress tests (Phase 5).",
    ]))
    sections.append(("12. Historical performance", performance))
    sections.append(("13. Forecast scenarios", ["_No forecasts are made (Phase 7). Nothing here predicts future prices._"]))
    sections.append(("14. Investment quality breakdown", [
        "_No score is given. Quality, risk and confidence will be reported separately, never as one number, "
        "and missing information will never count as neutral._"]))

    # 15. Data confidence
    confidence = [f"- Newest snapshot status: **{row['quality_status']}**"]
    event = parse_iso(row["event_time"])
    if event and collected:
        confidence.append(f"- The provider's own update time was {age(collected - event)} before we collected it.")
    else:
        confidence.append("- The provider gave no usable update time.")
    if issues:
        confidence.append("- Data problems recorded for this asset (all runs):")
        confidence += [f"  - {severity}: `{code}` x {count}" for severity, code, count in issues]
    else:
        confidence.append("- No data problems recorded for this asset.")
    confidence.append(f"- History: {len(series)} daily points"
                      + (f", {analytics.missing_days(series)} missing day(s)." if series else "."))
    confidence.append("- Source: one provider, not independently verified. Provider-reported data is not the same as true data.")
    sections.append(("15. Data confidence", confidence))

    sections.append(("16. Research confidence", _missing("independent sources and research modules (Phase 4)")))
    sections.append(("17. Forecast calibration", _missing("a forecast track record (Phase 7)")))
    sections.append(("18. Thesis invalidation conditions", [
        "_No thesis has been written. A thesis, and what would invalidate it, is yours to write before any decision._"]))

    # 19. Recommended next action
    if outcome == REJECT:
        why = "; ".join(f"{c.label}: {c.reason}" for c in criteria if c.status == FAIL)
        action = [f"- Stop here unless you change the thresholds. Reasons: {why}."]
    elif outcome == FURTHER:
        gaps_list = ", ".join(c.label.lower() for c in criteria if c.status == UNKNOWN)
        action = [f"- Checks that could not be made: {gaps_list}.",
                  "- Until those have data, this asset cannot be called eligible. Research modules arrive in Phases 4 and 5."]
        if history is None:
            action.append("- Run `cio ingest` to collect daily history for this asset.")
    else:
        action = ["- Eligible for human consideration only. This is not a buy recommendation. Write your thesis and "
                  "what would invalidate it first."]
    action.append("- Doing nothing is always a valid outcome.")
    sections.append(("19. Recommended next action", action))

    # 20. Evidence
    evidence = [f"- Provider: {row['provider']}" + (" (made-up sample data)" if row["is_mock"] else ""),
                f"- Newest snapshot: run `{row['run_id']}`, collected {row['collected_at']}, raw file `{row['raw_file']}`"]
    evidence += [f"- History raw file: `{path}` (collected {when})" for path, when in history_files]
    evidence.append("- Raw files are saved exactly as received, under the data folder.")
    sections.append(("20. Evidence and source references", evidence))

    title = f"{row['name'] or asset_id}" + (f" ({row['symbol'].upper()})" if row["symbol"] else "")
    lines = [f"# {title}: research report", "", f"**{banner(mode)}**", "",
             f"_Generated {to_iso(now)} by cio {__version__}. This report describes data. It is not investment advice._", ""]
    for heading, body in sections:
        lines += [f"## {heading}", "", *body, ""]
    return "\n".join(lines)
