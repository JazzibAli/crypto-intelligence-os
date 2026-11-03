"""Technical analysis of one asset's daily history, and a market-wide breadth count.

Technical analysis here DESCRIBES past prices. It does not predict, it gives no
signal, and it cannot show that an asset is a good investment. Whether any
indicator is useful is something to test (Phase 7), not assume.

Missing days: indicators are computed only on the latest unbroken stretch of
consecutive days, so they never bridge a gap.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

from cio import indicators as ind
from cio.formatting import money, percent, price

MIN_STRETCH = 20  # below this, nothing is calculated
Row = tuple[date, float, "float | None"]  # (day, price, volume)


@dataclass(frozen=True)
class TechnicalSummary:
    stretch_days: int
    stretch_start: date | None = None
    stretch_end: date | None = None
    last_price: float | None = None
    sma: dict | None = None  # {20: value or None, 50: ..., 200: ...}
    sma_cross: tuple | None = None  # (date, "above"/"below") for the 50-day versus the 200-day
    rsi14: float | None = None
    macd: tuple | None = None  # (line, signal, histogram)
    macd_cross: tuple | None = None
    bollinger: tuple | None = None
    volatility30: float | None = None
    range90: tuple | None = None
    range_all: tuple | None = None  # (low, high, position, days)
    volume_latest: float | None = None
    volume_ratio30: float | None = None
    overlays: dict | None = None  # {days: [(date, value), ...]} for drawing on the chart


def latest_stretch(rows: list[Row]) -> list[Row]:
    """The last run of consecutive days in a date-sorted list."""
    stretch: list[Row] = []
    for row in rows:
        if stretch and row[0] - stretch[-1][0] != timedelta(days=1):
            stretch = []
        stretch.append(row)
    return stretch


def analyze(rows: list[Row]) -> TechnicalSummary:
    stretch = latest_stretch(rows)
    if len(stretch) < MIN_STRETCH:
        return TechnicalSummary(stretch_days=len(stretch))

    days = [r[0] for r in stretch]
    prices = [r[1] for r in stretch]
    volumes = [r[2] for r in stretch]

    sma_all = {n: ind.sma_series(prices, n) for n in (20, 50, 200)}
    cross = ind.last_cross(sma_all[50], sma_all[200])
    line, signal, hist = ind.macd_series(prices)
    macd_cross = ind.last_cross(line, signal)

    recent_volumes = volumes[-30:]
    volume_ratio = None
    if len(recent_volumes) == 30 and all(v is not None for v in recent_volumes) and sum(recent_volumes) > 0:
        volume_ratio = recent_volumes[-1] / (sum(recent_volumes) / 30)

    range_all = ind.range_position(prices, len(prices))
    return TechnicalSummary(
        stretch_days=len(stretch), stretch_start=days[0], stretch_end=days[-1], last_price=prices[-1],
        sma={n: series[-1] for n, series in sma_all.items()},
        sma_cross=(days[cross[0]], cross[1]) if cross else None,
        rsi14=ind.rsi_series(prices, 14)[-1],
        macd=(line[-1], signal[-1], hist[-1]) if line[-1] is not None and signal[-1] is not None else None,
        macd_cross=(days[macd_cross[0]], macd_cross[1]) if macd_cross else None,
        bollinger=ind.bollinger_latest(prices, 20, 2.0),
        volatility30=ind.annualised_volatility(prices, 30),
        range90=ind.range_position(prices, 90),
        range_all=(*range_all, len(prices)) if range_all else None,
        volume_latest=volumes[-1], volume_ratio30=volume_ratio,
        overlays={n: [(d, v) for d, v in zip(days, series) if v is not None]
                  for n, series in sma_all.items() if n in (50, 200)},
    )


def _num(value: float) -> str:
    return f"{value:.4g}"


def describe(summary: TechnicalSummary) -> list[str]:
    """Markdown lines for the report's technical-analysis section."""
    if summary.stretch_days < MIN_STRETCH:
        return [f"_Not available: indicators need at least {MIN_STRETCH} unbroken daily points; "
                f"this asset has {summary.stretch_days}._"]

    s = summary
    lines = [f"- Computed on the latest unbroken stretch of {s.stretch_days} daily points "
             f"({s.stretch_start} to {s.stretch_end}). Indicators never bridge missing days.",
             f"- Trend: the latest price is {price(s.last_price)}. Compared with its moving averages (the mean of the last N days):"]
    for n in (20, 50, 200):
        value = s.sma[n]
        if value is None:
            lines.append(f"  - {n}-day average: n/a (needs {n} unbroken days; have {s.stretch_days})")
        else:
            gap = s.last_price / value - 1
            lines.append(f"  - {n}-day average {price(value)}: the price is {percent(abs(gap), signed=False)} "
                         f"{'above' if gap > 0 else 'below'} it")
    if s.sma[50] is not None and s.sma[200] is not None:
        state = "above" if s.sma[50] > s.sma[200] else "below"
        if s.sma_cross:
            when, direction = s.sma_cross
            note = f"; the last crossing was on {when} ({(s.stretch_end - when).days} days ago), moving {direction}"
        else:
            note = "; no crossing in this window"
        lines.append(f"- 50-day average versus 200-day average: the 50-day is {state} the 200-day{note}.")

    if s.rsi14 is None:
        lines.append("- RSI (14 days): n/a (the price did not move enough to calculate it)")
    else:
        lines.append(f"- RSI (14 days): {s.rsi14:.1f}. By convention above 70 is called overbought and below 30 oversold. "
                     "Those thresholds are conventions, not tested rules.")
    if s.macd is None:
        lines.append("- MACD (12, 26, 9): n/a (needs about 34 unbroken days)")
    else:
        line, signal, hist = s.macd
        position = "above" if line > signal else "below"
        cross = (f"; the last crossing was on {s.macd_cross[0]}, moving {s.macd_cross[1]}"
                 if s.macd_cross else "; no crossing in this window")
        lines.append(f"- MACD (12, 26, 9): line {_num(line)}, signal {_num(signal)}, histogram {_num(hist)}. "
                     f"The MACD line is {position} its signal line{cross}.")

    if s.bollinger:
        _, upper, lower, pct_b = s.bollinger
        lines.append(f"- Bollinger bands (20 days, 2 standard deviations): {price(lower)} to {price(upper)}. The price is at "
                     f"{pct_b:.0%} of the band range (0% = lower band, 100% = upper band; it can go beyond).")
    if s.volatility30 is not None:
        lines.append(f"- Volatility over the last 30 days: about {s.volatility30 * 100:.0f}% a year.")
    if s.range90:
        low, high, position = s.range90
        lines.append(f"- 90-day range: low {price(low)}, high {price(high)}. The price is {position:.0%} of the way from the low to the high.")
    if s.range_all and s.range_all[3] != 90:
        low, high, position, days = s.range_all
        lines.append(f"- {days}-day range: low {price(low)}, high {price(high)}. The price is {position:.0%} of the way from the low to the high.")
    if s.volume_ratio30 is not None:
        lines.append(f"- Volume: the latest 24-hour volume ({money(s.volume_latest)}) is {s.volume_ratio30:.2f} times its 30-day average.")

    lines += [
        "- Not available with this data: average true range (ATR) and support or resistance levels need each day's high "
        "and low, which the free data does not include.",
        "",
        "These indicators describe past prices only. They are not signals, and nothing here shows that they work: "
        "testing them on history is planned for Phase 7. Technical analysis alone cannot show that an asset is a good investment.",
    ]
    return lines


def market_breadth(db) -> dict:
    """How many assets are trending up? Counts over every asset with enough unbroken history."""
    with db.connect() as conn:
        by_asset = db.all_history_rows(conn)
    counts = {"assets": len(by_asset), "with_sma50": 0, "above_sma50": 0, "with_sma200": 0, "above_sma200": 0,
              "with_rsi": 0, "overbought": 0, "oversold": 0}
    for rows in by_asset.values():
        summary = analyze(rows)
        if summary.stretch_days < MIN_STRETCH:
            continue
        if summary.sma[50] is not None:
            counts["with_sma50"] += 1
            counts["above_sma50"] += summary.last_price > summary.sma[50]
        if summary.sma[200] is not None:
            counts["with_sma200"] += 1
            counts["above_sma200"] += summary.last_price > summary.sma[200]
        if summary.rsi14 is not None:
            counts["with_rsi"] += 1
            counts["overbought"] += summary.rsi14 > 70
            counts["oversold"] += summary.rsi14 < 30
    return counts
