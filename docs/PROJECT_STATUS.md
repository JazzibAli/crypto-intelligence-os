# Project status

Last updated: 2026-11-03 (UTC)

## Status words

- **Implemented**: the code or document exists.
- **Tested**: automated tests or a documented manual check passed. The table says where and when.
- **Verified**: confirmed on your own computer, or with real provider data.

Nothing is called tested or verified unless it was actually run.

## Objective

Crypto Intelligence OS (CIO): a local research, risk and paper-trading toolkit. Research and decision support only. No real-money trading. It must stay useful even if no real money is ever invested.

## Current phase

Phase 4b (tokenomics) on top of technical indicators (4a), the dashboard (3b), screener and reports (3a) and the data pipeline (2). Next: your live run and a look at the dashboard, then Phase 4c (macroeconomic data). See `ROADMAP.md`.

## Phase 1 (foundation)

Implemented and tested. **Verified:** you reported that `cio check` passes on your Linux computer.

## Phase 2 (data pipeline)

| Item | Implemented | Tested | Verified with real data |
|---|---|---|---|
| Mock provider (made-up, clearly labelled data) | Yes | Yes | Not applicable |
| CoinGecko provider (requests, pacing, retries, errors) | Yes | Only against a fake network (24 provider tests, mock and CoinGecko together) | **Not yet. Needs your key** |
| Validation and normalization | Yes | Yes: 32 tests | Not yet |
| Raw archive and SQLite database | Yes | Yes: 13 tests | Not yet |
| Ingestion run (fetch, save raw, check, store, re-run safely) | Yes | Yes: 15 tests | Not yet |
| Commands `cio ingest`, `cio status`, `cio top`, text reports | Yes | Yes: 15 command-line and 7 report tests | Not yet |
| Full-size mock run (250 assets x 365 days) | Yes | Manual: about 3 seconds, 91,250 rows, about 32 MB | Not yet |

## Phase 3a (screener and reports)

| Item | Implemented | Tested | Verified on your machine |
|---|---|---|---|
| Price-history calculations (`analytics.py`) | Yes | Yes: 17 tests, each expected number worked out by hand | Not yet |
| Screener (`screener.py`): pass, fail or not evaluated; outcomes | Yes | Yes: 15 tests, including every rule that missing information is never a pass | Not yet |
| Asset report (`report.py`): 20 sections | Yes | Yes: 15 tests, including hand-checked returns, largest fall, volatility and tokenomics ratios | Not yet |
| Commands `cio screen` and `cio report` | Yes | Yes: 9 tests | Not yet |

## Phase 3b (dashboard)

| Item | Implemented | Tested | Verified on your machine |
|---|---|---|---|
| Report-to-HTML converter (`markdown_lite.py`) | Yes | Yes: 11 tests, including that provider text cannot become HTML | Not yet |
| Price chart as SVG (`charts.py`) | Yes | Yes: 9 tests (gaps are not joined, points stay inside the drawing, labels escaped). Rendered to an image once and looked at | Not yet |
| Dashboard pages (`dashboard.py`) | Yes | Yes: 17 tests (self-contained pages, working links, hostile text, freshness, banners, empty states) | Not yet |
| Command `cio dashboard` | Yes | Yes: 5 command tests | Not yet |

## Phase 4a (technical indicators)

| Item | Implemented | Tested | Verified on your machine |
|---|---|---|---|
| Indicator maths (`indicators.py`) | Yes | Yes: 20 tests, each expected number worked out by hand (moving averages, RSI, MACD, bands, crossings, volatility) | Not yet |
| Technical analysis and breadth (`technical.py`) | Yes | Yes: 13 tests (hand-checked values, gaps cut the window, crossings, missing volume, breadth counts) | Not yet |
| Report section 4, chart averages, dashboard breadth, `cio indicators` | Yes | Yes: tests in the report, chart, dashboard and command test files. The chart with averages was rendered once and looked at | Not yet |

## Phase 4b (tokenomics)

| Item | Implemented | Tested | Verified on your machine |
|---|---|---|---|
| Tokenomics maths and wording (`tokenomics.py`) | Yes | Yes: 20 tests (implied supply, exact-day changes, unlock impact by hand, input checks, honest "not available" wording) | Not yet |
| Unlock calendar and database version 2 (`storage.py`) | Yes | Yes: tests for adding, listing, removing, the positive-amount rule, and upgrading a simulated version 1 database without losing data | Not yet. **Your database will upgrade itself the first time you run a command** |
| Commands `cio tokenomics`, `cio unlock add/list/remove`; report section 6; dashboard unlock table | Yes | Yes: tests in the command, report and dashboard files, including text that tries to inject HTML | Not yet |

**Test evidence:** 320 tests, all passing, run with Python's built-in `unittest` runner on 2026-11-03 in Claude's sandbox (Python 3.12.3, Linux). Command: `python -m unittest discover -s tests`.

## Known limitations

- **The live CoinGecko provider has never talked to the real service.** Its requests follow CoinGecko's documentation (read 2026-11-02) and are tested against a fake network. The first live run is the real test. Small differences from the documentation are possible.
- Not yet checked against the real service: whether the daily series ends with an extra "right now" point (handled either way), the shape of error messages, and whether the custom `User-Agent` is accepted.
- The screener has only four checks it can make. Three more (verified contract, holder concentration, exchange listings) have no data source, so **no asset can be "eligible"**. This is intended.
- On real data, many assets may show data warnings or missing values that mock data never has. The screener and report handle these cases (they are tested with damaged data), but real-data behaviour is unseen.
- **The dashboard has not been seen in a real browser.** It was rendered once with an old, limited renderer (which cannot show the card grid or dark mode), and its structure is tested. Real browsers should show it correctly, but report anything that looks wrong.
- The database upgrade from version 1 to 2 was tested on a simulated old database and on a full overlay, not on your actual file. If anything looks wrong after updating, tell me before adding data. Back up first with `cp data/live/cio.sqlite3 data/live/cio.sqlite3.backup` (or the same under `data/mock`).
- Mock supply never changes, so implied supply growth shows +0.0% on sample data. Real data will show real movement, and its meaning depends on the provider's method.
- The indicators were only ever calculated on mock data (random walks), so their values mean nothing. On real data they follow the same tested maths, but real data is unseen.
- Average true range and support or resistance levels are not available (no daily highs and lows in the free data).
- The dashboard is static: no sorting or filtering in the browser, and freshness labels are measured at the time the pages are made.
- The report's history statistics use at most one year of data and today's top assets (survivorship bias).
- CoinGecko's attribution wording and format are not yet verified.
- `pytest` itself was not run (not available in the sandbox). It should collect the same 320 tests.
- Only tested on Python 3.12. The project asks for 3.10 or newer.

## Known bugs

None known. One bug was found and fixed during Phase 2 testing: two runs started within the same second used the same run ID. A regression test covers it.

## Technical decisions

See `DECISIONS.md`.

## Database schema (version 1, SQLite)

`ingestion_runs`, `market_snapshots`, `daily_history`, `data_issues`. Every stored row names the raw file it came from. The screener and report only read; they never change data.

## Security controls in place

- `.env` is ignored by Git (tested)
- API keys cannot appear in printouts, are sent in a header and never in the URL, and are hidden in logs including error traces (tested)
- Misspelled settings are rejected, and error messages never print secret values (tested)
- Live trading is a constant that no setting can change (tested)
- Raw responses are never overwritten (tested)
- Mock and live data are stored in separate folders (tested)
- No wallet, exchange login or seed phrase is needed or accepted

## Outstanding tasks

1. You: copy this update into your project (see the instructions in the chat) and run the checks
2. You: create a free CoinGecko Demo key. Keep it only in `.env`. Never paste it into a chat
3. You: do the small live test run (`cio ingest --top 20 --history-top 5`), then `cio status`, `cio screen` and `cio report` on real data, and report what you see
4. You: run `cio dashboard`, open the pages in your browser, and tell me what looks wrong or confusing
5. Later: Pakistan regulatory and tax verification (separate track)

## Next development step

Phase 4c: macroeconomic data from official free sources (FRED needs a free key), once real data has been seen working.
