"""Plain data records shared by providers, validation and storage."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass(frozen=True)
class RawResponse:
    """One provider response, kept exactly as received (parsed JSON)."""

    provider: str
    kind: str  # "markets" or "history"
    name: str  # short label for the raw file name, e.g. "page-1" or a coin id
    url: str  # request URL without the query string
    params: dict  # query parameters (never contains secrets)
    fetched_at: datetime  # when we received it (UTC)
    http_status: int
    body: object
    is_mock: bool


@dataclass(frozen=True)
class Issue:
    """A data-quality finding. Problems are recorded, never silently fixed."""

    severity: str  # "info", "warning" or "error"
    code: str
    message: str
    asset_id: str | None = None


@dataclass(frozen=True)
class MarketSnapshot:
    """One asset's market numbers at one moment, as reported by a provider."""

    provider: str
    asset_id: str  # the provider's coin ID: stable, unlike tickers
    collected_at: datetime
    symbol: str | None
    name: str | None
    currency: str
    price: float | None
    market_cap: float | None
    volume_24h: float | None
    market_cap_rank: int | None
    fully_diluted_valuation: float | None
    circulating_supply: float | None
    total_supply: float | None
    max_supply: float | None
    event_time: datetime | None  # the provider's own "last updated" time
    quality_status: str  # "ok", "flagged" or "stale"
    is_mock: bool


@dataclass(frozen=True)
class DailyPoint:
    """One asset's value at 00:00 UTC on one date."""

    provider: str
    asset_id: str
    date: date
    observed_at: datetime
    currency: str
    price: float
    market_cap: float | None
    volume: float | None
    collected_at: datetime
    quality_status: str  # "ok" or "flagged"
    is_mock: bool


@dataclass
class ValidationResult:
    records: list = field(default_factory=list)
    issues: list[Issue] = field(default_factory=list)
    rejected: int = 0
