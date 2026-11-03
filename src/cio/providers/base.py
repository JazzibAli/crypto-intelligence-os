"""What every data provider must offer."""

from __future__ import annotations

from typing import Protocol

from cio.core.exceptions import CIOError
from cio.records import RawResponse

PER_PAGE_MAX = 250  # the largest page the market list accepts


class ProviderError(CIOError):
    """A provider call failed."""


class ProviderAuthError(ProviderError):
    """The provider rejected our credentials. Retrying cannot help."""


class Provider(Protocol):
    name: str
    is_mock: bool
    calls_made: int  # real network calls so far (retries included)

    def fetch_markets(self, top: int) -> list[RawResponse]:
        """The top ``top`` assets by market cap, as one or more pages."""
        ...

    def fetch_history(self, asset_id: str, days: int) -> RawResponse:
        """Daily history for one asset covering about ``days`` days."""
        ...
