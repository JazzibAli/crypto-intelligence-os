"""Simple, transparent calculations on daily price history.

Everything here is a pure function (no database, no network), so each one can be
checked by hand. A series is a list of ``(date, price)`` sorted by date.

The rule throughout: never guess across missing days. If a needed day is
missing, the result is ``None`` ("not available"), not an estimate.
"""

from __future__ import annotations

import math
from datetime import date, timedelta
from statistics import stdev

Series = list[tuple[date, float]]

DAYS_PER_YEAR = 365  # crypto trades every day


def simple_returns(series: Series) -> list[tuple[date, float]]:
    """Day-over-day change: price_today / price_yesterday - 1. Only for consecutive days."""
    return [
        (d1, p1 / p0 - 1)
        for (d0, p0), (d1, p1) in zip(series, series[1:])
        if (d1 - d0).days == 1 and p0 > 0
    ]


def log_returns(series: Series) -> list[float]:
    """ln(price_today / price_yesterday). Only for consecutive days."""
    return [
        math.log(p1 / p0)
        for (d0, p0), (d1, p1) in zip(series, series[1:])
        if (d1 - d0).days == 1 and p0 > 0 and p1 > 0
    ]


def period_return(series: Series, days: int) -> float | None:
    """price_last / price_(days earlier) - 1, or None if either exact day is missing."""
    if not series:
        return None
    prices = dict(series)
    end = series[-1][0]
    start = end - timedelta(days=days)
    if start in prices and prices[start] > 0:
        return prices[end] / prices[start] - 1
    return None


def max_drawdown(series: Series) -> tuple[float, date, date] | None:
    """The largest fall from a running peak: price / highest_price_so_far - 1.

    Returns (drawdown as a negative fraction, peak date, trough date).
    """
    if not series:
        return None
    peak_date, peak_price = series[0]
    worst = (0.0, peak_date, peak_date)
    for day, price in series:
        if price > peak_price:
            peak_date, peak_price = day, price
        drawdown = price / peak_price - 1
        if drawdown < worst[0]:
            worst = (drawdown, peak_date, day)
    return worst


def volatility(log_rets: list[float], min_observations: int = 20) -> tuple[float, float] | None:
    """Sample standard deviation of daily log returns, and the same scaled to a year.

    Annualised = daily x sqrt(365). Returns None when there are too few observations.
    """
    if len(log_rets) < min_observations:
        return None
    daily = stdev(log_rets)
    return daily, daily * math.sqrt(DAYS_PER_YEAR)


def best_and_worst_day(series: Series) -> tuple[tuple[date, float], tuple[date, float]] | None:
    returns = simple_returns(series)
    if not returns:
        return None
    return max(returns, key=lambda r: r[1]), min(returns, key=lambda r: r[1])


def missing_days(series: Series) -> int:
    """Calendar days between the first and last point that have no data."""
    if len(series) < 2:
        return 0
    return (series[-1][0] - series[0][0]).days + 1 - len(series)
