# Project status

Last updated: 2026-11-02 (UTC)

## Status words

- **Implemented**: the code or document exists.
- **Tested**: automated tests or a documented manual check passed. The table says where and when.
- **Verified**: confirmed on your own computer, or with real provider data.

Nothing is called tested or verified unless it was actually run.

## Objective

Crypto Intelligence OS (CIO): a local research, risk and paper-trading toolkit. Research and decision support only. No real-money trading. It must stay useful even if no real money is ever invested.

## Current phase

Phase 2: first data pipeline. Next: your first live run, then Phase 3 (dashboard and screener). See `ROADMAP.md`.

## Phase 1 (foundation)

Implemented and tested (see the test count below). **Verified:** you reported that `cio check` passes on your Linux computer.

## Phase 2 status

| Item | Implemented | Tested | Verified with real data |
|---|---|---|---|
| Mock provider (made-up, clearly labelled data) | Yes | Yes | Not applicable |
| CoinGecko provider (requests, pacing, retries, errors) | Yes | Only against a fake network (24 provider tests together with the mock provider) | **Not yet. Needs your key** |
| Validation and normalization (`validation.py`) | Yes | Yes: 32 tests | Not yet |
| Raw archive and SQLite database (`storage.py`) | Yes | Yes: 13 tests | Not yet |
| Ingestion run: fetch, save raw, check, store, re-run safely (`pipeline.py`) | Yes | Yes: 15 tests | Not yet |
| Text reports (`cio status`, `cio top`, run summary) | Yes | Yes: 7 tests | Not yet |
| Commands `cio ingest`, `cio status`, `cio top` | Yes | Yes: 15 command-line tests | Not yet |
| New setting `CIO_COINGECKO_CALLS_PER_MINUTE`, quieter console logging | Yes | Yes | Not yet |
| Full-size mock run (250 assets x 365 days) | Yes | Manual: finished in about 3 seconds, 91,250 rows, about 32 MB | Not yet |
| Documentation | Yes | Not applicable | Not yet |

**Test evidence:** 142 tests, all passing, run with Python's built-in `unittest` runner on 2026-11-02 in Claude's sandbox (Python 3.12.3, Linux). Command: `python -m unittest discover -s tests`. Per file: config 19, command line 15, pipeline 15, providers 24, validation 32, storage 13, logging 11, reporting 7, safety 4, project files 2.

## Known limitations

- **The live CoinGecko provider has never talked to the real service.** Its requests follow CoinGecko's documentation (read 2026-11-02), and it is tested against a fake network. The first live run is the real test. Small differences from the documentation are possible.
- Not yet checked against the real service: whether the daily series ends with an extra "right now" point (handled either way), the shape of error messages, and whether the custom `User-Agent` is accepted.
- CoinGecko's attribution wording and format are not yet verified.
- `pytest` itself was not run (not available in the sandbox). It should collect the same 142 tests.
- Only tested on Python 3.12. The project asks for 3.10 or newer.
- Every day's first run needs one call per asset. See the README table for monthly costs.
- Mock data has no flaws, so it never shows flagged rows. The validation tests cover those cases with damaged data.

## Known bugs

None known. One bug was found and fixed during testing: two runs started within the same second used the same run ID. A regression test covers it.

## Technical decisions

See `DECISIONS.md`.

## Data providers

CoinGecko free Demo plan. Facts and sources are in `DECISIONS.md`.

## Database schema (version 1, SQLite)

`ingestion_runs` (one row per run), `market_snapshots` (one row per asset per run), `daily_history` (one row per asset per date), `data_issues` (every warning and error). Every stored row names the raw file it came from.

## Security controls in place

- `.env` is ignored by Git (tested)
- API keys cannot appear in printouts (tested), are sent in a header and never in the URL (tested), and are hidden in logs including error traces (tested)
- Misspelled settings are rejected, and error messages never print secret values (tested)
- Live trading is a constant that no setting can change (tested)
- Raw responses are never overwritten (tested)
- Mock and live data are stored in separate folders (tested)
- No wallet, exchange login or seed phrase is needed or accepted

## Outstanding tasks

1. You: copy the Phase 2 update into your project and run the README steps with sample data
2. You: create a free CoinGecko Demo key. Keep it only in `.env`. Never paste it into a chat
3. You: do the small live test run (`cio ingest --top 20 --history-top 5`) and report what you see
4. Later: Pakistan regulatory and tax verification (separate track)

## Next development step

After the live run works: Phase 3, starting with the dashboard's Market Overview page and a screener that shows "not evaluated" for anything it cannot check.
