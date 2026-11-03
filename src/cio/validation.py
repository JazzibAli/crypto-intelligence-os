"""Validation and normalization of provider responses.

Raw JSON goes in. Clean records and a list of issues come out.

Rules
-----
* A problem becomes an ``Issue``. Nothing is silently fixed or guessed.
* An unusable number becomes ``None`` (missing). It is never replaced by 0 or an estimate.
* A market row without a usable asset id is rejected.
* Findings that affect many data points are reported once with a count and a few examples.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

from cio.core.timeutil import parse_iso
from cio.records import (
    DailyPoint,
    Issue,
    MarketSnapshot,
    RawResponse,
    ValidationResult,
)

MARKET_STALE_AFTER = timedelta(hours=1)  # a market row older than this is called "stale"
FUTURE_TOLERANCE = timedelta(minutes=5)  # clocks differ a little; more than this is suspicious
MAX_DAILY_MOVE = 0.5  # flag day-to-day price changes beyond +/-50% (flagged, not removed)
HISTORY_STALE_DAYS = 2  # newest history date older than this many days is "stale"
SUPPLY_TOLERANCE = 1.0001
MARKET_CAP_MISMATCH = 0.5  # price x circulating supply vs reported market cap
EXAMPLES = 5  # how many example dates to show in a summary message
DAY_MS = 86_400_000


def _number(value: object) -> float | None:
    """A finite number, or None. Booleans are not numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _text(value: object) -> str | None:
    return value.strip() if isinstance(value, str) and value.strip() else None


def _read_number(
    item: dict,
    key: str,
    notes: list[Issue],
    asset_id: str,
    *,
    positive: bool = False,
    required: bool = False,
) -> float | None:
    value = item.get(key)
    if value is None:
        if required:
            notes.append(Issue("warning", f"missing_{key}", f"{key} is missing", asset_id))
        return None
    number = _number(value)
    if number is None:
        notes.append(Issue("warning", f"invalid_{key}", f"{key} is not a usable number", asset_id))
        return None
    if number < 0 or (positive and number == 0):
        notes.append(
            Issue("warning", f"out_of_range_{key}", f"{key} has an impossible value ({number:g})", asset_id)
        )
        return None
    return number


def validate_markets(
    raw: RawResponse,
    *,
    seen_ids: set[str] | None = None,
    stale_after: timedelta = MARKET_STALE_AFTER,
) -> ValidationResult:
    """Check one page of the market list and turn it into ``MarketSnapshot`` records.

    ``seen_ids`` lets several pages of one run share duplicate detection.
    """
    result = ValidationResult()
    seen = seen_ids if seen_ids is not None else set()
    collected_at = raw.fetched_at
    body = raw.body

    if not isinstance(body, list):
        result.issues.append(
            Issue("error", "markets_body_not_a_list", f"expected a list but got {type(body).__name__}")
        )
        return result

    for index, item in enumerate(body):
        if not isinstance(item, dict):
            result.rejected += 1
            result.issues.append(Issue("error", "market_item_not_an_object", f"item {index} is not an object"))
            continue
        asset_id = _text(item.get("id"))
        if asset_id is None:
            result.rejected += 1
            result.issues.append(Issue("error", "missing_id", f"item {index} has no usable id"))
            continue
        if asset_id in seen:
            result.rejected += 1
            result.issues.append(
                Issue("warning", "duplicate_id", "listed more than once; the first entry was kept", asset_id)
            )
            continue
        seen.add(asset_id)

        notes: list[Issue] = []
        symbol = _text(item.get("symbol"))
        name = _text(item.get("name"))
        if symbol is None:
            notes.append(Issue("warning", "missing_symbol", "symbol is missing", asset_id))
        if name is None:
            notes.append(Issue("warning", "missing_name", "name is missing", asset_id))

        price = _read_number(item, "current_price", notes, asset_id, positive=True, required=True)
        market_cap = _read_number(item, "market_cap", notes, asset_id, required=True)
        volume = _read_number(item, "total_volume", notes, asset_id, required=True)
        fdv = _read_number(item, "fully_diluted_valuation", notes, asset_id)
        circulating = _read_number(item, "circulating_supply", notes, asset_id)
        total_supply = _read_number(item, "total_supply", notes, asset_id)
        max_supply = _read_number(item, "max_supply", notes, asset_id)

        rank = item.get("market_cap_rank")
        if rank is not None and (isinstance(rank, bool) or not isinstance(rank, int) or rank < 1):
            notes.append(Issue("warning", "invalid_market_cap_rank", "market_cap_rank is not a positive whole number", asset_id))
            rank = None

        if circulating is not None and total_supply and circulating > total_supply * SUPPLY_TOLERANCE:
            notes.append(Issue("warning", "circulating_exceeds_total", "circulating supply is larger than total supply", asset_id))
        if total_supply is not None and max_supply and total_supply > max_supply * SUPPLY_TOLERANCE:
            notes.append(Issue("warning", "total_exceeds_max", "total supply is larger than max supply", asset_id))
        if price and circulating and market_cap:
            implied = price * circulating
            if abs(implied / market_cap - 1) > MARKET_CAP_MISMATCH:
                notes.append(
                    Issue("warning", "market_cap_mismatch", "price x circulating supply differs a lot from the reported market cap", asset_id)
                )

        event_time = parse_iso(item.get("last_updated"))
        stale = False
        if event_time is None:
            notes.append(Issue("warning", "missing_event_time", "last_updated is missing or unreadable", asset_id))
        elif event_time - collected_at > FUTURE_TOLERANCE:
            notes.append(Issue("warning", "event_time_in_future", "last_updated is later than the time we received it", asset_id))
        elif collected_at - event_time > stale_after:
            stale = True
            hours = (collected_at - event_time).total_seconds() / 3600
            notes.append(Issue("warning", "stale_data", f"provider data is {hours:.1f} hours old", asset_id))

        result.issues.extend(notes)
        result.records.append(
            MarketSnapshot(
                provider=raw.provider,
                asset_id=asset_id,
                collected_at=collected_at,
                symbol=symbol,
                name=name,
                currency="usd",
                price=price,
                market_cap=market_cap,
                volume_24h=volume,
                market_cap_rank=rank,
                fully_diluted_valuation=fdv,
                circulating_supply=circulating,
                total_supply=total_supply,
                max_supply=max_supply,
                event_time=event_time,
                quality_status="stale" if stale else ("flagged" if notes else "ok"),
                is_mock=raw.is_mock,
            )
        )
    return result


def _day(stamp_ms: int) -> date:
    return datetime.fromtimestamp(stamp_ms / 1000, tz=timezone.utc).date()


def validate_history(raw: RawResponse, asset_id: str, *, requested_days: int) -> ValidationResult:
    """Check one asset's history and turn it into ``DailyPoint`` records.

    A daily point is the value at 00:00 UTC. Points at other times (such as a
    "right now" point at the end of the series) are dropped and counted.
    """
    result = ValidationResult()
    body = raw.body
    names = ("prices", "market_caps", "total_volumes")
    if not isinstance(body, dict) or not all(isinstance(body.get(n), list) for n in names):
        result.issues.append(
            Issue("error", "history_body_invalid", "expected prices, market_caps and total_volumes lists", asset_id)
        )
        return result

    series: dict[str, dict[int, float | None]] = {}
    malformed = duplicates = 0
    for name in names:
        points: dict[int, float | None] = {}
        for item in body[name]:
            if (
                not isinstance(item, (list, tuple))
                or len(item) != 2
                or isinstance(item[0], bool)
                or not isinstance(item[0], (int, float))
                or not math.isfinite(item[0])
            ):
                malformed += 1
                continue
            stamp = int(item[0])
            if stamp in points:
                duplicates += 1
                continue
            points[stamp] = _number(item[1])
        series[name] = points

    def warn(code: str, message: str) -> None:
        result.issues.append(Issue("warning", code, message, asset_id))

    if malformed:
        warn("malformed_points", f"{malformed} data point(s) were not [time, value] pairs and were ignored")
    if duplicates:
        warn("duplicate_points", f"{duplicates} repeated timestamp(s); the first value was kept")

    prices = series["prices"]
    daily_stamps = sorted(s for s in prices if s % DAY_MS == 0)
    off_midnight = len(prices) - len(daily_stamps)
    if off_midnight:
        severity = "info" if off_midnight == 1 else "warning"
        result.issues.append(
            Issue(severity, "non_midnight_points_dropped", f"{off_midnight} point(s) not at 00:00 UTC were dropped", asset_id)
        )

    kept: list[tuple[int, float, float | None, float | None]] = []
    bad_price = missing_cap = missing_volume = 0
    for stamp in daily_stamps:
        price = prices[stamp]
        if price is None or price <= 0:
            bad_price += 1
            continue
        cap = series["market_caps"].get(stamp)
        if cap is None or cap < 0:
            missing_cap += 1
            cap = None
        volume = series["total_volumes"].get(stamp)
        if volume is None or volume < 0:
            missing_volume += 1
            volume = None
        kept.append((stamp, price, cap, volume))

    if bad_price:
        warn("invalid_price_points_dropped", f"{bad_price} day(s) had a missing, zero or negative price and were dropped")
    if missing_cap:
        warn("missing_market_cap_points", f"market cap is missing or invalid on {missing_cap} day(s)")
    if missing_volume:
        warn("missing_volume_points", f"volume is missing or invalid on {missing_volume} day(s)")

    if not kept:
        result.issues.append(Issue("error", "no_daily_points", "no usable daily points were found", asset_id))
        return result

    missing_dates: list[date] = []
    missing_total = 0
    big_moves: list[date] = []
    for (stamp0, price0, _, _), (stamp1, price1, _, _) in zip(kept, kept[1:]):
        gap = (stamp1 - stamp0) // DAY_MS
        if gap > 1:
            missing_total += gap - 1
            for step in range(1, gap):
                if len(missing_dates) < EXAMPLES:
                    missing_dates.append(_day(stamp0 + step * DAY_MS))
        elif abs(price1 / price0 - 1) > MAX_DAILY_MOVE:
            big_moves.append(_day(stamp1))
    if missing_total:
        shown = ", ".join(d.isoformat() for d in missing_dates)
        warn("missing_days", f"{missing_total} day(s) are missing between the first and last point (for example {shown})")
    if big_moves:
        shown = ", ".join(d.isoformat() for d in big_moves[:EXAMPLES])
        warn("extreme_daily_move", f"price moved more than {MAX_DAILY_MOVE:.0%} in a day on {len(big_moves)} day(s) (for example {shown})")

    if len(kept) < 0.9 * requested_days:
        result.issues.append(
            Issue("info", "history_shorter_than_requested", f"got {len(kept)} daily point(s) for {requested_days} requested day(s)", asset_id)
        )

    newest = _day(kept[-1][0])
    fetched_day = raw.fetched_at.astimezone(timezone.utc).date()
    if (fetched_day - newest).days > HISTORY_STALE_DAYS:
        warn("history_stale", f"the newest data point is from {newest.isoformat()}")

    for stamp, price, cap, volume in kept:
        observed = datetime.fromtimestamp(stamp / 1000, tz=timezone.utc)
        result.records.append(
            DailyPoint(
                provider=raw.provider,
                asset_id=asset_id,
                date=observed.date(),
                observed_at=observed,
                currency="usd",
                price=price,
                market_cap=cap,
                volume=volume,
                collected_at=raw.fetched_at,
                quality_status="ok" if cap is not None and volume is not None else "flagged",
                is_mock=raw.is_mock,
            )
        )
    return result
