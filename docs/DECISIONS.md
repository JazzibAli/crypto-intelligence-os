# Decisions and assumptions

Dates are UTC. "Verified" means the provider's own page was read on that date.

## Decisions

| ID | Date | Decision | Why |
|---|---|---|---|
| D-001 | 2026-10-31 | Modular monolith in Python, one repository | Simplest thing that can grow |
| D-002 | 2026-10-31 | Local-first storage. **Superseded by D-010** | |
| D-003 | 2026-11-02 | Standard library plus python-dotenv only. Pydantic is postponed (it was planned for Phase 2) | Hand-written checks could be run and tested completely before handing them over, and there is nothing extra to install. Revisit for Phase 6, where agent outputs need strict schemas |
| D-004 | 2026-10-31 | Live trading is a constant in `safety.py`, not a setting | Nothing in `.env` can switch it on |
| D-005 | 2026-10-31 | UTC timestamps everywhere | Avoids time-zone confusion |
| D-006 | 2026-10-31 | Assets are identified by provider ID (plus contract address when known), never by ticker | Tickers are not unique |
| D-007 | 2026-10-31 | Missing data stays missing and is shown as "not evaluated", never as a neutral score | Prevents hidden guesses |
| D-008 | 2026-10-31 | Mock mode is the default and mock data is always labelled | Safe to run without keys |
| D-009 | 2026-10-31 | Tests use `unittest` style so they run with no extra packages; `pytest` collects them too | Lets them run anywhere |
| D-010 | 2026-11-02 | SQLite (built into Python) for the MVP database instead of DuckDB | No install, fully testable, plenty fast for about 100,000 rows. DuckDB can be added later if analysis needs it |
| D-011 | 2026-11-02 | HTTP with Python's built-in `urllib`; the network call is a replaceable function | No extra package, and tests can use a fake network |
| D-012 | 2026-11-02 | Mock and live data use separate folders (`data/mock`, `data/live`), each with its own database | They can never mix |
| D-013 | 2026-11-02 | A daily history point is the value at 00:00 UTC on a date. Points at other times are dropped and counted | One value per date; the current price comes from the market snapshot |
| D-014 | 2026-11-02 | The API key is sent in a header, never in the URL | Keeps it out of logs and saved request records |
| D-015 | 2026-11-02 | Later runs fetch only missing days, assets already current are skipped, and each run has a call limit (default 300) | Protects the 10,000 calls a month allowance |
| D-016 | 2026-11-02 | Only warnings and errors are stored as data issues. Information-level notes are only logged | Keeps the issue list meaningful |
| D-017 | 2026-11-02 | The screener reports each check as pass, fail or not evaluated. Any failure rejects. Unchecked items mean "further research required". "Eligible" is only reachable when nothing is unchecked. Watchlist is the user's choice | Follows the specification: missing information is never neutral, a failed critical check blocks the decision, eligibility is not a buy signal |
| D-018 | 2026-11-02 | Default thresholds ($50M market cap, $1M volume, 180 days of history) are experimental and configurable. They come from the specification's examples | They are starting points, not investment rules |
| D-019 | 2026-11-02 | Data integrity (stale data or no usable price) fails the screen. Minor warnings (such as supply figures that disagree) are reported but do not reject | A rejection should mean something serious; minor warnings stay visible in the report |
| D-020 | 2026-11-02 | The report gives no score, forecast or recommendation. Sections without data say "Not available yet" and name what is missing | Quality, risk and confidence must not be merged into one misleading number |
| D-021 | 2026-11-03 | The dashboard is a set of generated, static HTML pages (`cio dashboard`) instead of Streamlit | Streamlit cannot run in the author's sandbox, so it would reach you untested. Generated pages need no extra package, work offline, are fully testable, and cannot run code. Streamlit can still be added later if you need sorting and filtering |
| D-022 | 2026-11-03 | The pages contain no JavaScript and load nothing external; a Content-Security-Policy tag enforces this. All text is HTML-escaped | Provider-supplied text (names, symbols) is untrusted input and must never become code |
| D-023 | 2026-11-03 | FRESH and STALE labels on the dashboard are measured at generation time, and the pages say so | A static page cannot know how old it is when you open it |
| D-024 | 2026-11-03 | Asset pages reuse the report: the Markdown report is converted to HTML by a small converter that supports only what the report uses | One source of truth for the report text |
| D-025 | 2026-11-03 | Indicators are calculated only on the latest unbroken stretch of consecutive days, and need at least 20 days | They must never bridge missing days or guess values |
| D-026 | 2026-11-03 | No average true range (ATR) and no support or resistance levels | They need each day's high and low. The free data has one price per day. Showing a substitute would be a guess |
| D-027 | 2026-11-03 | Indicators are descriptive only. The report and dashboard say they are not signals and that their usefulness is untested | Specification: technical analysis must not independently establish investment quality; usefulness is a Phase 7 question |
| D-028 | 2026-11-03 | Standard definitions: Wilder-smoothed RSI(14), MACD(12, 26, 9) with EMAs started from a simple average, Bollinger(20, 2) with population standard deviation | Common conventions; other tools may start their averages differently and differ slightly |
| D-029 | 2026-11-03 | Market breadth counts only assets with enough unbroken history for each average | Counting assets without enough data would hide the gap |
| D-030 | 2026-11-03 | Token unlocks are typed in by you. Each needs a source address (recorded, never opened) and is always shown as "user-entered, unverified" | No free, reliable automatic unlock source has been verified. An unsourced number would be a guess |
| D-031 | 2026-11-03 | Absence of unlock entries is never presented as absence of unlocks | Nobody typing something in is not evidence |
| D-032 | 2026-11-03 | Supply growth is implied (market cap divided by price per day) and labelled as implied | The free plan has no historical supply (Enterprise-only). The workaround inherits the provider's method, so it is an indicator, not a fact |
| D-033 | 2026-11-03 | Database schema version 2 adds the `token_unlocks` table. Opening an older database upgrades it automatically and keeps its data | A simple, tested migration step; version 1 databases keep working |
| D-034 | 2026-11-03 | The report gives no vesting, allocation or treasury figures; it lists them as not available | They need project documents or on-chain data |

## Data provider: CoinGecko Demo plan

**Plan facts** (pricing page, read 2026-10-31): <https://www.coingecko.com/en/api/pricing>

- Free Demo plan with 10,000 call credits a month. One call costs one credit.
- 1 year of daily and hourly history. Historical circulating and total supply are Enterprise-only, so there is no point-in-time supply for backtests.
- Attribution is required on the Demo plan. The exact wording and format have **not** been checked yet; check CoinGecko's attribution rules before publishing the dashboard.

**API facts** (documentation, read 2026-11-02):

- Base URL for Demo keys: `https://api.coingecko.com/api/v3`. API reference: <https://docs.coingecko.com/demo/reference/endpoint-overview>
- Authentication: header `x-cg-demo-api-key` (a query parameter also exists; we do not use it). Creating a key: <https://docs.coingecko.com/docs/setting-up-your-api-key>
- `GET /coins/markets`: required `vs_currency`; optional `order` (default `market_cap_desc`), `per_page` (1 to 250, default 100), `page`, `sparkline`. Each row has `id`, `symbol`, `name`, `current_price`, `market_cap`, `market_cap_rank`, `fully_diluted_valuation`, `total_volume`, `circulating_supply`, `total_supply`, `max_supply`, `last_updated` and more. Most numbers can be null.
- `GET /coins/{id}/market_chart`: required `vs_currency` and `days`; `interval=daily` is allowed. Returns `prices`, `market_caps` and `total_volumes`, each a list of `[timestamp in milliseconds, value]`. Daily data is stamped 00:00 UTC; the last completed UTC day is available 10 minutes after midnight. The Demo plan reaches back 365 days only. <https://docs.coingecko.com/demo/reference/coins-id-market-chart>
- Errors and limits (<https://docs.coingecko.com/docs/errors-and-rate-limits>): the Demo plan allows 100 calls a minute, and every request counts, including failed ones. 401 means a missing or invalid key, 429 means too many requests, 403 means blocked. Older CoinGecko pages mention 30 a minute, so the default speed is 30.
- **Not verified against real responses yet:** whether the daily series ends with an extra "right now" point (the code handles both), the exact shape of error bodies, and whether a custom `User-Agent` is accepted. The first live run will show.

## Assumptions (tell me if any are wrong)

- Linux, Debian/Ubuntu family unless you say otherwise
- A modest computer with about 4 GB of RAM and 2 GB of free disk (a full 365-day backfill of 250 assets takes about 30 MB)
- No Python experience yet, so concepts are explained as they appear
- Weekly hours are unknown, so effort is given in hours
- Internet access for installs and API calls

## Open items

- Pakistan regulatory and tax verification (separate track, primary sources only)
- A second data source for deeper history (candidate: Binance public market data; availability from your network is unverified)
- Check CoinGecko's attribution wording before the dashboard is published
