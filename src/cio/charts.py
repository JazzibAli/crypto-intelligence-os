"""Charts drawn as inline SVG: no JavaScript, no image files, nothing downloaded."""

from __future__ import annotations

import html
from datetime import date, timedelta

from cio.formatting import price as fmt_price

Series = list[tuple[date, float]]


def _runs(series: Series) -> list[Series]:
    """Split into stretches of consecutive days, so gaps are never drawn as if data existed."""
    runs: list[Series] = []
    for point in series:
        if runs and point[0] - runs[-1][-1][0] == timedelta(days=1):
            runs[-1].append(point)
        else:
            runs.append([point])
    return runs


OVERLAY_COLOURS = ("var(--warn)", "var(--ok)")


def price_chart_svg(series: Series, *, width: int = 720, height: int = 260, label: str = "Daily price",
                    overlays: list[tuple[str, Series, str]] | None = None) -> str:
    """A line chart of daily prices. ``overlays`` are extra lines (label, points, dash pattern)."""
    if len(series) < 2:
        return "<p class='muted'>No chart: fewer than two daily points are stored for this asset.</p>"

    low = min(price for _, price in series)
    high = max(price for _, price in series)
    if high == low:
        low, high = low * 0.99, high * 1.01
    # Leave room for the longest price label (tiny prices have many digits).
    label_width = max(len(fmt_price(high)), len(fmt_price(low)))
    left, right, top, bottom = max(72, 7 * label_width + 14), 14, 14, 30
    first, last = series[0][0], series[-1][0]
    span = max((last - first).days, 1)

    def x(day: date) -> float:
        return left + (day - first).days / span * (width - left - right)

    def y(value: float) -> float:
        return top + (high - value) / (high - low) * (height - top - bottom)

    shapes = []
    for run in _runs(series):
        if len(run) == 1:
            shapes.append(f"<circle cx='{x(run[0][0]):.1f}' cy='{y(run[0][1]):.1f}' r='2' fill='currentColor'/>")
        else:
            points = " ".join(f"{x(day):.1f},{y(value):.1f}" for day, value in run)
            shapes.append(f"<polyline points='{points}' fill='none' stroke='currentColor' stroke-width='1.6' "
                          "stroke-linejoin='round'/>")

    for index, (_, points, dash) in enumerate(overlays or []):
        for run in _runs(points):
            if len(run) >= 2:
                coordinates = " ".join(f"{x(day):.1f},{y(value):.1f}" for day, value in run)
                shapes.append(f"<polyline points='{coordinates}' fill='none' "
                              f"stroke='{OVERLAY_COLOURS[index % len(OVERLAY_COLOURS)]}' stroke-width='1.4' "
                              f"stroke-dasharray='{dash}'/>")

    description = (f"{label}, {first} to {last}. Lowest {fmt_price(min(p for _, p in series))}, "
                   f"highest {fmt_price(max(p for _, p in series))}. Linear scale.")
    return (
        f"<svg viewBox='0 0 {width} {height}' role='img' aria-label='{html.escape(description, quote=True)}' "
        "class='chart'>"
        f"<title>{html.escape(description)}</title>"
        f"<line x1='{left}' y1='{top}' x2='{left}' y2='{height - bottom}' stroke='var(--line)'/>"
        f"<line x1='{left}' y1='{height - bottom}' x2='{width - right}' y2='{height - bottom}' stroke='var(--line)'/>"
        f"<text x='{left - 6}' y='{top + 10}' text-anchor='end' class='axis'>{html.escape(fmt_price(high))}</text>"
        f"<text x='{left - 6}' y='{height - bottom}' text-anchor='end' class='axis'>{html.escape(fmt_price(low))}</text>"
        f"<text x='{left}' y='{height - 8}' class='axis'>{first}</text>"
        f"<text x='{width - right}' y='{height - 8}' text-anchor='end' class='axis'>{last}</text>"
        f"{''.join(shapes)}</svg>"
    )
