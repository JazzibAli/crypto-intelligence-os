"""Technical indicators: plain functions on lists of prices, each checkable by hand.

Conventions
-----------
* A "series" function returns a list as long as its input, with ``None`` where the
  indicator is not defined yet (not enough history). Nothing is ever filled in.
* Prices must be consecutive days. Callers pass only an unbroken stretch, so an
  indicator never bridges missing days (see ``cio.technical``).
* Indicators describe the past. They are not signals, and nothing here claims they work.
"""

from __future__ import annotations

import math
from statistics import pstdev

Values = list[float]


def sma_series(values: Values, n: int) -> list[float | None]:
    """Simple moving average: the mean of the last n values."""
    if n < 1:
        raise ValueError("n must be at least 1")
    return [sum(values[i - n + 1:i + 1]) / n if i >= n - 1 else None for i in range(len(values))]


def ema_series(values: Values, n: int) -> list[float | None]:
    """Exponential moving average. Starts from the simple average of the first n values,
    then each step is price x alpha + previous x (1 - alpha), with alpha = 2 / (n + 1)."""
    if n < 1:
        raise ValueError("n must be at least 1")
    out: list[float | None] = [None] * len(values)
    if len(values) < n:
        return out
    alpha = 2 / (n + 1)
    out[n - 1] = sum(values[:n]) / n
    for i in range(n, len(values)):
        out[i] = values[i] * alpha + out[i - 1] * (1 - alpha)
    return out


def rsi_series(values: Values, n: int = 14) -> list[float | None]:
    """Relative Strength Index with Wilder's smoothing.

    RSI = 100 - 100 / (1 + average gain / average loss). The first averages are simple
    means of the first n changes; after that avg = (previous avg x (n - 1) + new value) / n.
    All gains and no losses gives 100. No movement at all is undefined (None).
    """
    out: list[float | None] = [None] * len(values)
    if n < 1 or len(values) <= n:
        return out
    changes = [b - a for a, b in zip(values, values[1:])]
    gain = sum(max(c, 0.0) for c in changes[:n]) / n
    loss = sum(max(-c, 0.0) for c in changes[:n]) / n

    def rsi(avg_gain: float, avg_loss: float) -> float | None:
        if avg_loss == 0:
            return None if avg_gain == 0 else 100.0
        return 100 - 100 / (1 + avg_gain / avg_loss)

    out[n] = rsi(gain, loss)
    for i in range(n, len(changes)):
        gain = (gain * (n - 1) + max(changes[i], 0.0)) / n
        loss = (loss * (n - 1) + max(-changes[i], 0.0)) / n
        out[i + 1] = rsi(gain, loss)
    return out


def macd_series(values: Values, fast: int = 12, slow: int = 26, signal: int = 9):
    """MACD: (line, signal line, histogram). line = EMA(fast) - EMA(slow);
    signal = EMA of the line; histogram = line - signal."""
    ema_fast, ema_slow = ema_series(values, fast), ema_series(values, slow)
    line: list[float | None] = [
        a - b if a is not None and b is not None else None for a, b in zip(ema_fast, ema_slow)
    ]
    first = next((i for i, v in enumerate(line) if v is not None), None)
    signal_line: list[float | None] = [None] * len(values)
    if first is not None:
        smoothed = ema_series([v for v in line[first:]], signal)
        signal_line[first:] = smoothed
    histogram = [a - b if a is not None and b is not None else None for a, b in zip(line, signal_line)]
    return line, signal_line, histogram


def bollinger_latest(values: Values, n: int = 20, k: float = 2.0):
    """Bollinger bands for the last n values: (middle, upper, lower, percent_b).

    middle = mean; upper/lower = middle +/- k x population standard deviation;
    percent_b = (price - lower) / (upper - lower). None if not enough values or no movement."""
    if len(values) < n:
        return None
    window = values[-n:]
    middle = sum(window) / n
    spread = k * pstdev(window)
    if spread == 0:
        return None
    lower, upper = middle - spread, middle + spread
    return middle, upper, lower, (values[-1] - lower) / (upper - lower)


def range_position(values: Values, n: int):
    """The lowest and highest of the last n values, and where the latest sits between them
    (0 = at the low, 1 = at the high). None if not enough values or the price never moved."""
    if len(values) < n:
        return None
    window = values[-n:]
    low, high = min(window), max(window)
    if high == low:
        return None
    return low, high, (values[-1] - low) / (high - low)


def last_cross(a: list[float | None], b: list[float | None]):
    """Where series ``a`` last crossed ``b``: (index, "above" or "below"), or None.

    "above" means a moved from below b to above b. Touching without crossing is not a cross."""
    side = 0
    found = None
    for i, (x, y) in enumerate(zip(a, b)):
        if x is None or y is None or x == y:
            continue
        now = 1 if x > y else -1
        if side and now != side:
            found = (i, "above" if now > 0 else "below")
        side = now
    return found


def annualised_volatility(values: Values, n: int = 30) -> float | None:
    """Standard deviation of the last n daily log returns, times sqrt(365). Needs n + 1 values."""
    if len(values) < n + 1:
        return None
    window = values[-(n + 1):]
    logs = [math.log(b / a) for a, b in zip(window, window[1:])]
    mean = sum(logs) / n
    daily = math.sqrt(sum((x - mean) ** 2 for x in logs) / (n - 1))
    return daily * math.sqrt(365)
