"""Tokenomics: supply, dilution, supply growth and a token-unlock calendar.

What we have: the provider's supply figures at each snapshot, plus market cap and price for
each day of history. What we do NOT have, and never invent: insider allocations, vesting
schedules, foundation or treasury holdings, staking emissions, burns, governance rights.
The free data plan has no historical supply, so supply growth here is IMPLIED (market cap
divided by price) and is labelled that way. Unlock entries are typed in by you, with a
source, and are always shown as unverified.
"""

from __future__ import annotations

from datetime import date, timedelta
from urllib.parse import urlparse

from cio.core.exceptions import InputError
from cio.formatting import money, percent, price

SUPPLY_TOLERANCE = 1.0001


def implied_supply(rows: list[tuple[date, float, float | None]]) -> list[tuple[date, float]]:
    """Circulating supply implied by each day: market cap / price. Days missing either are left out."""
    return [(day, cap / px) for day, px, cap in rows if cap is not None and cap > 0 and px > 0]


def supply_change(series: list[tuple[date, float]], days: int) -> float | None:
    """Change in implied supply over exactly ``days`` days, or None if either day is missing."""
    if not series:
        return None
    values = dict(series)
    end = series[-1][0]
    start = end - timedelta(days=days)
    return values[end] / values[start] - 1 if start in values and values[start] > 0 else None


def full_window_change(series: list[tuple[date, float]]) -> tuple[float, int] | None:
    """(change, days) between the first and last implied-supply points."""
    if len(series) < 2:
        return None
    span = (series[-1][0] - series[0][0]).days
    return (series[-1][1] / series[0][1] - 1, span) if span >= 1 else None


def check_unlock_input(date_text: str, amount: float, source: str, today: date) -> date:
    """Validate what you typed for an unlock. Returns the parsed date."""
    try:
        when = date.fromisoformat(date_text)
    except ValueError:
        raise InputError(f"'{date_text}' is not a date. Use the form 2026-12-31.") from None
    if when.year < 2009 or when > today + timedelta(days=365 * 15):
        raise InputError(f"{when} is not a believable unlock date.")
    if not amount > 0:
        raise InputError("the token amount must be greater than zero.")
    parsed = urlparse(source.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise InputError("a source is required: give the address (starting with http:// or https://) of the page "
                         "or document where you found this unlock. It is not opened, only recorded.")
    return when


def unlock_impact(unlock, row) -> dict:
    """What an unlock means next to today's numbers. Anything that cannot be worked out is None."""
    tokens = unlock["token_amount"]
    px, circulating = row["price"], row["circulating_supply"]
    value = tokens * px if px is not None else None
    return {
        "share_of_circulating": tokens / circulating if circulating else None,
        "value": value,
        "share_of_market_cap": value / row["market_cap"] if value is not None and row["market_cap"] else None,
        "times_daily_volume": value / row["volume_24h"] if value is not None and row["volume_24h"] else None,
    }


def upcoming(unlocks: list, today: date, within_days: int) -> list:
    end = today + timedelta(days=within_days)
    return [u for u in unlocks if today <= date.fromisoformat(u["unlock_date"]) <= end]


def _tokens(value: float | None) -> str:
    return "n/a" if value is None else f"{value:,.0f}"


def describe(row, caps: list[tuple[date, float, float | None]], unlocks: list, today: date) -> list[str]:
    """Markdown lines for the report's tokenomics section."""
    circulating, total, maximum = row["circulating_supply"], row["total_supply"], row["max_supply"]
    fdv, cap = row["fully_diluted_valuation"], row["market_cap"]
    lines = [
        f"- Circulating supply: {_tokens(circulating)}",
        f"- Total supply: {_tokens(total)}",
        f"- Maximum supply: {_tokens(maximum)}",
        f"- Fully diluted valuation (FDV): {money(fdv)}",
        "- These figures are provider-reported and were not independently verified.",
    ]
    if circulating and total:
        lines.append(f"- Circulating / total supply: {percent(circulating / total, signed=False)}")
    if circulating and maximum:
        lines.append(f"- Circulating / maximum supply: {percent(circulating / maximum, signed=False)}")
    ceiling = maximum or total
    if circulating and ceiling and circulating <= ceiling * SUPPLY_TOLERANCE:
        lines.append(f"- Not circulating yet: {percent(1 - circulating / ceiling, signed=False)} of the "
                     f"{'maximum' if maximum else 'total'} supply.")
    if fdv and cap:
        lines.append(f"- FDV is {fdv / cap:.2f}x the market cap. A ratio above 1 means some tokens are not "
                     "circulating yet, which can mean future dilution. It is an indicator, not proof.")
    if row["price"] and ceiling and fdv and abs(row["price"] * ceiling / fdv - 1) > 0.05:
        lines.append("- Note: the reported FDV differs by more than 5% from price x "
                     f"{'maximum' if maximum else 'total'} supply. The provider may calculate it differently.")

    series = implied_supply(caps)
    if len(series) >= 2:
        lines.append("- Supply growth, implied from the stored history (market cap divided by price for each day):")
        for days in (30, 90, 180):
            lines.append(f"  - {days} days: {percent(supply_change(series, days))}")
        window = full_window_change(series)
        if window:
            change, span = window
            text = f"  - Whole stored window ({span} days): {percent(change)}"
            if span >= 90:
                text += f", about {percent((1 + change) ** (365 / span) - 1)} a year"
            lines.append(text)
        lines.append("  - This is implied, not reported: the free plan has no historical supply (it is Enterprise-only). "
                     "It inherits the provider's method. Rising implied supply suggests new tokens entering circulation "
                     "(emissions or unlocks). Falling suggests burns or a change in method. It is an indicator, not proof.")
    else:
        lines.append("- Supply growth: n/a (needs at least two days of stored history with a market cap).")

    future = upcoming(unlocks, today, 365)
    if not unlocks:
        lines.append("- Token unlocks: none entered for this asset. That is NOT evidence that none exist. "
                     "Add what you find with `cio unlock add` (a source is required).")
    elif not future:
        lines.append(f"- Token unlocks: {len(unlocks)} entered, none in the next 365 days.")
    else:
        lines.append(f"- Token unlocks you entered for the next 365 days (user-entered, unverified):")
        for unlock in future:
            impact = unlock_impact(unlock, row)
            parts = [f"{_tokens(unlock['token_amount'])} tokens"]
            if impact["share_of_circulating"] is not None:
                parts.append(f"{percent(impact['share_of_circulating'], signed=False)} of circulating supply")
            if impact["value"] is not None:
                parts.append(f"worth {money(impact['value'])} at today's price")
            if impact["share_of_market_cap"] is not None:
                parts.append(f"{percent(impact['share_of_market_cap'], signed=False)} of market cap")
            if impact["times_daily_volume"] is not None:
                parts.append(f"{impact['times_daily_volume']:.2f}x the latest 24-hour volume")
            lines.append(f"  - {unlock['unlock_date']}: " + ", ".join(parts) + f". Source: {unlock['source_url']}")
        for days in (30, 90, 365):
            tokens = sum(u["token_amount"] for u in upcoming(unlocks, today, days))
            share = tokens / circulating if circulating and tokens else None
            lines.append(f"  - Within {days} days: {_tokens(tokens)} tokens" + (f" ({percent(share, signed=False)} of circulating supply)" if share else ""))
        lines.append("  - Unlocked tokens are not necessarily sold. These numbers show scale, not selling.")

    lines += [
        "- Not available: team and insider allocations, vesting schedules, foundation and treasury holdings, staking "
        "emissions, burns and buybacks, governance rights, utility and demand drivers. They need project documents "
        "or on-chain data; no free automatic source is used.",
    ]
    return lines
