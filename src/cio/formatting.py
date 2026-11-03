"""Small helpers that turn numbers and times into readable text."""

from __future__ import annotations

from datetime import timedelta


def banner(mode: str) -> str:
    if mode == "mock":
        return "MOCK DATA - made-up samples for testing. These are NOT real market prices."
    return ("LIVE DATA - as reported by CoinGecko, not independently verified. "
            "Data provided by CoinGecko (https://www.coingecko.com).")


def age(delta: timedelta) -> str:
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 90:
        return f"{seconds} s"
    if seconds < 5400:
        return f"{round(seconds / 60)} min"
    if seconds < 172800:
        return f"{round(seconds / 3600)} h"
    return f"{seconds // 86400} d"


def money(value: float | None) -> str:
    if value is None:
        return "n/a"
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(value) >= limit:
            return f"${value / limit:,.2f}{suffix}"
    return f"${value:,.0f}"


def price(value: float | None) -> str:
    if value is None:
        return "n/a"
    if value >= 1:
        return f"${value:,.2f}"
    return "$" + (format(value, ".8f").rstrip("0").rstrip(".") or "0")


def percent(value: float | None, *, signed: bool = True) -> str:
    if value is None:
        return "n/a"
    return f"{value * 100:+.1f}%" if signed else f"{value * 100:.1f}%"
