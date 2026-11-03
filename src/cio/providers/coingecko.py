"""CoinGecko provider (free "Demo" plan).

Facts below were read from CoinGecko's own documentation on 2026-10-31
(see docs/DECISIONS.md for the links):

* Base URL for Demo keys: https://api.coingecko.com/api/v3
* The key goes in the ``x-cg-demo-api-key`` header (never in the URL, so it
  cannot leak into logs or saved request records).
* Market list: GET /coins/markets (``per_page`` at most 250).
* History: GET /coins/{id}/market_chart (``interval=daily``). The Demo plan only
  reaches back 365 days.
* Every request counts toward the rate limit, including failed ones.
"""

from __future__ import annotations

import http.client
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from cio import __version__
from cio.core.config import Secret
from cio.core.timeutil import utc_now
from cio.providers.base import PER_PAGE_MAX, ProviderAuthError, ProviderError
from cio.records import RawResponse

log = logging.getLogger("cio.providers.coingecko")

BASE_URL = "https://api.coingecko.com/api/v3"
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
MAX_WAIT_SECONDS = 120.0


@dataclass(frozen=True)
class TransportResult:
    status: int
    headers: Mapping[str, str]
    body: bytes


class TransportError(Exception):
    """The request never got an HTTP answer (no network, timeout, ...)."""


def urllib_transport(url: str, headers: Mapping[str, str], timeout: float) -> TransportResult:
    """Send one GET request using only the standard library."""
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return TransportResult(response.status, dict(response.headers), response.read())
    except urllib.error.HTTPError as exc:  # the server answered with an error status
        return TransportResult(exc.code, dict(exc.headers or {}), exc.read())
    except (urllib.error.URLError, http.client.HTTPException, OSError) as exc:
        raise TransportError(str(exc)) from None


def _header(headers: Mapping[str, str], name: str) -> str | None:
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return None


class CoinGeckoProvider:
    name = "coingecko"
    is_mock = False

    def __init__(
        self,
        api_key: Secret,
        *,
        calls_per_minute: int = 30,
        timeout: float = 30.0,
        max_retries: int = 4,
        backoff_base: float = 2.0,
        rate_limit_backoff: float = 15.0,
        transport: Callable[[str, Mapping[str, str], float], TransportResult] = urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        clock=utc_now,
        base_url: str = BASE_URL,
    ) -> None:
        if calls_per_minute < 1:
            raise ValueError("calls_per_minute must be at least 1")
        self._key = api_key
        self._min_interval = 60.0 / calls_per_minute
        self._timeout = timeout
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self._rate_limit_backoff = rate_limit_backoff
        self._transport = transport
        self._sleep = sleep
        self._monotonic = monotonic
        self._clock = clock
        self._base_url = base_url
        self._last_call_at: float | None = None
        self.calls_made = 0

    # ---- public API -------------------------------------------------------------

    def fetch_markets(self, top: int) -> list[RawResponse]:
        per_page = min(PER_PAGE_MAX, top)
        pages_needed = -(-top // per_page)  # round up
        pages = []
        for page in range(1, pages_needed + 1):
            params = {
                "vs_currency": "usd",
                "order": "market_cap_desc",
                "per_page": per_page,
                "page": page,
                "sparkline": "false",
            }
            pages.append(self._get("/coins/markets", params, kind="markets", name=f"page-{page}"))
        return pages

    def fetch_history(self, asset_id: str, days: int) -> RawResponse:
        path = f"/coins/{urllib.parse.quote(asset_id, safe='')}/market_chart"
        params = {"vs_currency": "usd", "days": days, "interval": "daily"}
        return self._get(path, params, kind="history", name=asset_id)

    # ---- internals ---------------------------------------------------------------

    def _throttle(self) -> None:
        now = self._monotonic()
        if self._last_call_at is not None:
            wait = self._last_call_at + self._min_interval - now
            if wait > 0:
                self._sleep(wait)
                now = self._monotonic()
        self._last_call_at = now

    def _get(self, path: str, params: dict, *, kind: str, name: str) -> RawResponse:
        url = f"{self._base_url}{path}"
        full_url = f"{url}?{urllib.parse.urlencode(params)}"
        headers = {
            "x-cg-demo-api-key": self._key.reveal(),
            "Accept": "application/json",
            "User-Agent": f"cio/{__version__}",
        }

        for attempt in range(self._max_retries + 1):
            self._throttle()
            self.calls_made += 1
            retry_after: float | None = None
            base = self._backoff_base
            try:
                result = self._transport(full_url, headers, self._timeout)
            except TransportError as exc:
                problem = f"network problem: {exc}"
            else:
                status = result.status
                if status == 200:
                    try:
                        body = json.loads(result.body.decode("utf-8"))
                    except (UnicodeDecodeError, ValueError):
                        problem = "the answer was not valid JSON"
                    else:
                        return RawResponse(
                            provider=self.name,
                            kind=kind,
                            name=name,
                            url=url,
                            params=dict(params),
                            fetched_at=self._clock(),
                            http_status=status,
                            body=body,
                            is_mock=False,
                        )
                elif status == 401:
                    raise ProviderAuthError(
                        "CoinGecko rejected the API key (HTTP 401). Check CIO_COINGECKO_API_KEY "
                        "in .env and make sure it is a free Demo key."
                    )
                elif status in RETRY_STATUSES:
                    problem = f"HTTP {status}"
                    if status == 429:
                        base = self._rate_limit_backoff
                    header_value = _header(result.headers, "retry-after")
                    try:
                        retry_after = float(header_value) if header_value else None
                    except ValueError:
                        retry_after = None
                else:
                    snippet = result.body[:200].decode("utf-8", "replace").replace("\n", " ")
                    raise ProviderError(f"CoinGecko answered HTTP {status} for {path}: {snippet}")

            if attempt == self._max_retries:
                raise ProviderError(f"{problem} for {path} (gave up after {attempt + 1} attempts)")
            delay = min(max(base * 2**attempt, retry_after or 0.0), MAX_WAIT_SECONDS)
            log.warning("%s for %s; waiting %.0f s before retry %d", problem, path, delay, attempt + 1)
            self._sleep(delay)
        raise ProviderError("unreachable")  # pragma: no cover
