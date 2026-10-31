# Decisions and assumptions

Dates are UTC. "Verified" means the provider's own page was read on that date.

## Decisions

| ID | Date | Decision | Why |
|---|---|---|---|
| D-001 | 2026-10-31 | Modular monolith in Python, one repository | Simplest thing that can grow |
| D-002 | 2026-10-31 | Local-first storage: DuckDB from Phase 3 | One file, no server, good for analysis |
| D-003 | 2026-10-31 | Phase 1 uses the standard library plus python-dotenv. Pydantic arrives in Phase 2 | Pydantic is most useful for checking provider responses; fewer packages to install now |
| D-004 | 2026-10-31 | Live trading is a constant in `safety.py`, not a setting | Nothing in `.env` can switch it on |
| D-005 | 2026-10-31 | UTC timestamps everywhere | Avoids time-zone confusion |
| D-006 | 2026-10-31 | Assets are identified by provider ID (plus contract address when known), never by ticker | Tickers are not unique |
| D-007 | 2026-10-31 | Missing data stays missing and is shown as "not evaluated", never as a neutral score | Prevents hidden guesses |
| D-008 | 2026-10-31 | Mock mode is the default and mock data is always labelled | Safe to run without keys |
| D-009 | 2026-10-31 | Tests use `unittest` style so they run with no extra packages; `pytest` collects them too | Lets them run anywhere, including environments without pytest |

## Data provider: CoinGecko Demo plan (verified 2026-10-31)

Source: https://www.coingecko.com/en/api/pricing

- Free Demo plan with 10,000 call credits a month. One call costs one credit.
- Rate limit: the pricing page shows 100 calls a minute. Some older CoinGecko pages show 30. Throttle conservatively until your own dashboard confirms it.
- History: 1 year of daily and hourly data. Five-minute data covers only the last day.
- Historical circulating and total supply are Enterprise-only, so there is no point-in-time supply for backtests.
- Attribution ("Data provided by CoinGecko" with a link) is required on the Demo plan.
- Endpoints and response fields are not yet verified. Phase 2 starts by reading `docs.coingecko.com`.

## Assumptions (tell me if any are wrong)

- Linux, Debian/Ubuntu family unless you say otherwise
- A modest computer with about 4 GB of RAM and 2 GB of free disk
- No Python experience yet, so concepts are explained as they appear
- Weekly hours are unknown, so effort is given in hours
- Internet access for installs and API calls

## Open items

- Pakistan regulatory and tax verification (separate track, primary sources only)
- A second data source for deeper history (candidate: Binance public market data; availability from your network is unverified)
- Create a free CoinGecko Demo key before Phase 2
