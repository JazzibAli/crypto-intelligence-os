"""Mock provider: made-up sample data for tests and for trying the tool offline.

Every asset is obviously fake (ids like ``mock-coin-001``) so mock data can
never be mistaken for real market data. It has the same shape as real
CoinGecko responses, so all the real validation code runs on it.
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable
from datetime import datetime, timedelta, timezone

from cio.core.timeutil import to_iso, utc_now
from cio.providers.base import PER_PAGE_MAX, ProviderError
from cio.records import RawResponse

_ID = re.compile(r"^mock-coin-(\d{3,})$")
_DAY_MS = 86_400_000


def _ms(moment: datetime) -> int:
    return int(moment.timestamp() * 1000)


class MockProvider:
    name = "mock"
    is_mock = True

    def __init__(self, *, seed: int = 1, clock: Callable[[], datetime] = utc_now) -> None:
        self._seed = seed
        self._clock = clock
        self.calls_made = 0  # no network is ever used

    def _profile(self, rank: int) -> dict:
        rng = random.Random(f"{self._seed}:{rank}")
        price = 10 ** rng.uniform(-3, 4)
        market_cap = 5e11 / rank**1.2  # falls steadily with rank
        circulating = market_cap / price
        return {
            "rank": rank,
            "price": price,
            "market_cap": market_cap,
            "circulating": circulating,
            "total": circulating * 1.1,
            "max": None if rank % 3 else circulating * 1.5,
            "volume": market_cap * rng.uniform(0.01, 0.2),
        }

    def fetch_markets(self, top: int) -> list[RawResponse]:
        fetched_at = self._clock()
        pages: list[RawResponse] = []
        page_number = 1
        while (page_number - 1) * PER_PAGE_MAX < top:
            first = (page_number - 1) * PER_PAGE_MAX + 1
            last = min(page_number * PER_PAGE_MAX, top)
            rows = []
            for rank in range(first, last + 1):
                p = self._profile(rank)
                rows.append(
                    {
                        "id": f"mock-coin-{rank:03d}",
                        "symbol": f"mk{rank:03d}",
                        "name": f"MOCK Coin {rank:03d}",
                        "current_price": p["price"],
                        "market_cap": p["market_cap"],
                        "market_cap_rank": rank,
                        "fully_diluted_valuation": p["price"] * p["total"],
                        "total_volume": p["volume"],
                        "circulating_supply": p["circulating"],
                        "total_supply": p["total"],
                        "max_supply": p["max"],
                        "last_updated": to_iso(fetched_at),
                    }
                )
            pages.append(
                RawResponse(
                    provider=self.name,
                    kind="markets",
                    name=f"page-{page_number}",
                    url="mock://sample-data/markets",
                    params={"vs_currency": "usd", "page": page_number, "per_page": PER_PAGE_MAX},
                    fetched_at=fetched_at,
                    http_status=200,
                    body=rows,
                    is_mock=True,
                )
            )
            page_number += 1
        return pages

    def fetch_history(self, asset_id: str, days: int) -> RawResponse:
        match = _ID.match(asset_id)
        if not match:
            raise ProviderError(f"unknown mock asset: {asset_id}")
        profile = self._profile(int(match.group(1)))
        fetched_at = self._clock()
        today = fetched_at.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        rng = random.Random(f"{self._seed}:{asset_id}:history")

        # Walk backwards from today's price so the series ends where the market list says.
        prices = [profile["price"]]
        for _ in range(days - 1):
            prices.append(prices[-1] / math.exp(rng.gauss(0, 0.03)))
        prices.reverse()

        points_price, points_cap, points_volume = [], [], []
        for index, price in enumerate(prices):
            moment = today - timedelta(days=days - 1 - index)
            cap = price * profile["circulating"]
            points_price.append([_ms(moment), price])
            points_cap.append([_ms(moment), cap])
            points_volume.append([_ms(moment), cap * rng.uniform(0.01, 0.2)])
        # Like the real service, finish with a "right now" point that is not at midnight.
        if fetched_at > today:
            now_ms = _ms(fetched_at)
            points_price.append([now_ms, profile["price"]])
            points_cap.append([now_ms, profile["market_cap"]])
            points_volume.append([now_ms, profile["volume"]])

        return RawResponse(
            provider=self.name,
            kind="history",
            name=asset_id,
            url=f"mock://sample-data/history/{asset_id}",
            params={"vs_currency": "usd", "days": days, "interval": "daily"},
            fetched_at=fetched_at,
            http_status=200,
            body={"prices": points_price, "market_caps": points_cap, "total_volumes": points_volume},
            is_mock=True,
        )
