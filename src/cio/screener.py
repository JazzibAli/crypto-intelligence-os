"""The screener: which assets pass simple checks, and which checks could not be made?

It reports each check as ``pass``, ``fail`` or ``not_evaluated``. Missing
information is never treated as a pass or as a neutral score.

Outcomes
--------
* ``reject``: at least one check failed.
* ``further_research_required``: every check we could make passed, but some
  checks cannot be made yet (no data source), or a value was missing.
* ``eligible_for_human_consideration``: every check passed and none was left
  unchecked. This cannot happen until more data sources exist. It would never
  mean "buy".

Putting an asset on a watchlist is your decision, not the screener's.

The default thresholds are EXPERIMENTAL starting points. They are not investment
rules, and they are meant to be changed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from cio.core.timeutil import parse_iso
from cio.formatting import money
from cio.storage import Database

PASS, FAIL, UNKNOWN = "pass", "fail", "not_evaluated"
REJECT = "reject"
FURTHER = "further_research_required"
ELIGIBLE = "eligible_for_human_consideration"
OUTCOMES = (REJECT, FURTHER, ELIGIBLE)

# Checks that need data we do not collect yet. They are always reported, so the gap is visible.
UNCHECKED = (
    ("verified_contract", "Contract verified and audited", "needs contract and audit data (not collected yet)"),
    ("holder_concentration", "Holder concentration is acceptable", "needs on-chain holder data (not collected yet)"),
    ("exchange_count", "Listed on at least two reputable exchanges", "needs exchange listing data (not collected yet)"),
)


@dataclass(frozen=True)
class ScreenConfig:
    min_market_cap: float = 50_000_000.0
    min_volume_24h: float = 1_000_000.0
    min_history_days: int = 180

    def __post_init__(self) -> None:
        if self.min_market_cap < 0 or self.min_volume_24h < 0:
            raise ValueError("thresholds cannot be negative")
        if self.min_history_days < 1:
            raise ValueError("min_history_days must be at least 1")


@dataclass(frozen=True)
class CriterionResult:
    key: str
    label: str
    status: str  # "pass", "fail" or "not_evaluated"
    reason: str


@dataclass(frozen=True)
class ScreenResult:
    asset_id: str
    symbol: str | None
    name: str | None
    market_cap_rank: int | None
    collected_at: datetime | None
    outcome: str
    criteria: list[CriterionResult] = field(default_factory=list)

    def with_status(self, status: str) -> list[CriterionResult]:
        return [c for c in self.criteria if c.status == status]


def explain(result: ScreenResult) -> str:
    """One line saying why an asset got its outcome."""
    if result.outcome == REJECT:
        return "; ".join(f"{c.label}: {c.reason}" for c in result.criteria if c.status == FAIL)
    unchecked_keys = {key for key, _, _ in UNCHECKED}
    extra = [c for c in result.criteria if c.status == UNKNOWN and c.key not in unchecked_keys]
    return "; ".join(f"{c.label}: {c.reason}" for c in extra) or "all checks we can make passed"


def decide(criteria: list[CriterionResult]) -> str:
    if any(c.status == FAIL for c in criteria):
        return REJECT
    if any(c.status == UNKNOWN for c in criteria):
        return FURTHER
    return ELIGIBLE


def _threshold(key: str, label: str, value: float | None, minimum: float) -> CriterionResult:
    if value is None:
        return CriterionResult(key, label, UNKNOWN, "the provider gave no value")
    if value >= minimum:
        return CriterionResult(key, label, PASS, f"{money(value)} is at least {money(minimum)}")
    return CriterionResult(key, label, FAIL, f"{money(value)} is below the minimum {money(minimum)}")


def evaluate(snapshot, history: dict | None, config: ScreenConfig) -> list[CriterionResult]:
    """Run every check on one asset's newest snapshot row and its history summary."""
    results = [
        _threshold("market_cap", "Market cap", snapshot["market_cap"], config.min_market_cap),
        _threshold("volume_24h", "24-hour trading volume", snapshot["volume_24h"], config.min_volume_24h),
    ]

    label = f"At least {config.min_history_days} days of daily history"
    if history is None:
        results.append(CriterionResult("history_days", label, UNKNOWN, "no daily history has been collected"))
    elif history["days"] >= config.min_history_days:
        results.append(CriterionResult("history_days", label, PASS, f"{history['days']} days"))
    else:
        results.append(CriterionResult(
            "history_days", label, FAIL,
            f"only {history['days']} days (minimum {config.min_history_days})"))

    integrity = "Data is fresh and has a usable price"
    if snapshot["quality_status"] == "stale":
        results.append(CriterionResult("data_integrity", integrity, FAIL, "the provider's data was stale when collected"))
    elif snapshot["price"] is None:
        results.append(CriterionResult("data_integrity", integrity, FAIL, "no usable price"))
    elif parse_iso(snapshot["event_time"]) is None:
        results.append(CriterionResult("data_integrity", integrity, UNKNOWN, "the provider gave no usable update time"))
    else:
        note = "" if snapshot["quality_status"] == "ok" else " (minor data warnings are recorded; see the report)"
        results.append(CriterionResult("data_integrity", integrity, PASS, "fresh with a usable price" + note))

    for key, text, reason in UNCHECKED:
        results.append(CriterionResult(key, text, UNKNOWN, reason))
    return results


def screen_assets(db: Database, config: ScreenConfig) -> list[ScreenResult]:
    """Screen every asset in the newest market snapshot, in rank order."""
    with db.connect() as conn:
        rows = db.latest_snapshots(conn, 100_000)
        histories = db.history_stats_by_asset(conn)
    results = []
    for row in rows:
        criteria = evaluate(row, histories.get(row["asset_id"]), config)
        results.append(ScreenResult(
            asset_id=row["asset_id"], symbol=row["symbol"], name=row["name"],
            market_cap_rank=row["market_cap_rank"], collected_at=parse_iso(row["collected_at"]),
            outcome=decide(criteria), criteria=criteria,
        ))
    return results
