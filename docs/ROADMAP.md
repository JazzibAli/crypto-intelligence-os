# Development roadmap

These are planning estimates for one beginner working alone, not promises. Effort is in **hours of focused work**. Calendar time depends on your hours per week: at 8 to 10 hours a week the whole plan is roughly 6 to 8 months. Phases can be paused or reordered. Do not start a phase until the previous one meets its "done when" line.

| Phase | What you get | Effort | Complexity |
|---|---|---|---|
| 0 | Requirements, MVP scope, risks (these docs) | 2-4 h | Low |
| 1 | Project foundation (this folder) | 3-6 h | Low |
| 2 | First data pipeline | 15-25 h | Medium |
| 3 | Database, dashboard, screener | 20-30 h | Medium |
| 4 | Research modules, one at a time | 10-20 h each | Medium-High |
| 5 | Risk and security engine | 20-30 h | Medium-High |
| 6 | AI research agents | 25-40 h | High |
| 7 | Quantitative research | 30-50 h | High |
| 8 | Paper trading and portfolio | 20-30 h | Medium |
| 9 | Automation and deployment | 15-25 h | Medium |
| 10 | Continuous improvement | ongoing | Medium |

**The MVP is Phases 0 to 3.** Everything after that is optional and independently useful.

## Phase 0: Requirements and feasibility (done)

- **Deliverables:** `MVP_SCOPE.md`, `ROADMAP.md`, `RISKS.md`, `DECISIONS.md`
- **Done when:** you have read them and agree with the scope.

## Phase 1: Project foundation (done: you reported `cio check` passing)

- **Features:** project layout, virtual environment, dependency file, settings from `.env`, logging with UTC times and secret redaction, safety lock, `cio check`, tests, docs.
- **Depends on:** Linux, Python 3.10+, Git.
- **Decisions:** standard library first (Pydantic arrives in Phase 2); tests written so they run with plain `unittest` and with `pytest`.
- **Tests:** settings, logging, safety rules, command line, template files.
- **Done when:** the tests pass on your machine, `cio check` shows no `[FAIL]`, and your first Git commit exists without `.env` in it.

## Phase 2: First data pipeline (CoinGecko free Demo plan) - delivered; waiting for your live run

- **Features:** list of the top ~250 coins; 1-year daily history (then only the missing days); raw JSON saved untouched; validation with every problem recorded; normalization into SQLite; throttling and retry with backoff; mock provider; freshness checks; `cio ingest`, `cio status`, `cio top`.
- **Depends on:** Phase 1 and a free CoinGecko Demo key (stored only in `.env`) for live data.
- **Decisions:** see `DECISIONS.md` (D-003, D-010 to D-015). Endpoints and fields were read from CoinGecko's documentation on 2026-11-02.
- **Tests:** mock provider; a fake network for the CoinGecko provider (retries, 429, 401, bad JSON, pacing); bad data cases; re-runs; partial failures; full command line.
- **Done when:** a live run that you start stores real data, `cio status` shows it fresh, running again does not duplicate anything, and failures are visible.
- **Risks:** 10,000 calls a month on the free plan; real responses may differ from the documentation in small ways (the live provider has only been tested against a fake network so far); attribution rules.

## Phase 3: Screener, reports, dashboard

**3a (delivered): screener and research report**

- `cio screen` (configurable checks; pass, fail or not evaluated; outcomes reject, further research or eligible) and `cio report` (20-section Markdown report with price-history statistics and evidence references).

**3b (delivered; waiting for your look): dashboard**

- **Features:** `cio dashboard` writes static HTML pages: overview (freshness, market totals, largest assets, screener results, data problems) and one page per asset (facts, daily price chart, full report). No JavaScript, nothing downloaded, mock/live banner, attribution on live pages.
- **Decision:** generated HTML instead of Streamlit (see `DECISIONS.md`, D-021).
- **Tests:** pages are self-contained, links work, hostile provider text cannot become HTML, freshness labels, empty states, chart geometry, command line.
- **Done when:** you have opened the pages in your browser, they look right, and (once your live run works) they show real data.
- **Not yet done:** sorting and filtering in the browser (the pages are static); a look at the pages in a real browser by the author (only a rough render was possible).

## Phase 4: Research modules (each one separate and tested)

- **4a (delivered; waiting for your look): technical indicators.** `indicators.py` and `technical.py`: moving averages, RSI, MACD, Bollinger bands, volatility, ranges, volume ratio, crossings; section 4 of the report; moving-average lines and a market breadth block on the dashboard; `cio indicators`. Descriptive only: no signals. Average true range and support/resistance need daily highs and lows, which the free data lacks.
- **4b (delivered; waiting for your look): tokenomics.** `tokenomics.py`: supply and dilution figures from stored provider data, supply growth implied from market cap and price, a manual token-unlock calendar (`cio unlock`, source required, always unverified), report section 6, dashboard unlock table, database version 2 with an automatic upgrade. No automatic unlock source is assumed.
- **4c (next): macroeconomic data** (below).
- **4c: macroeconomic data** from official free sources (FRED needs a free key).
- **4d: on-chain data** for one network.
- **4e: news** from official sources and RSS.
- **Each is done when** it returns structured output with evidence references and a list of missing information, and has tests.

## Phase 5: Risk and security

- **Features:** asset risk register; quality, risk and confidence reported separately; stress tests (10%, 20%, 40%, 60%, 80% falls, liquidity loss, stablecoin depeg, and more); rejection gates; data-quality blocking; basic security checks using free sources.
- **Done when:** a failed critical check demonstrably blocks an "eligible" result, and a test proves a high quality score cannot override a veto.

## Phase 6: AI research agents

- **Features:** structured output schemas, one agent at a time, evidence citations, contradiction handling, prompt-injection safeguards, evaluation sets. Deterministic code comes first.
- **Cost note:** language-model access may cost money. Decide then. The platform stays useful without agents.
- **Done when:** agent output is validated, cites evidence, and is rejected when evidence is missing.

## Phase 7: Quantitative research

- **Features:** backtesting with fees, spreads and slippage; walk-forward testing; benchmark comparison; forecast tracking and calibration.
- **Limit:** the free data covers one year and is survivorship-biased. A second data source may be needed.
- **Done when:** tests prove there is no look-ahead, costs are included, and limitations are written down.

## Phase 8: Paper trading and portfolio

- **Features:** simulated orders with fees and slippage, trade log, reconciliation, performance tracking, risk monitoring. Everything is labelled SIMULATED.
- **Done when:** portfolio performance can be reproduced exactly from the trade log.

## Phase 9: Automation and deployment

- **Features:** scheduled runs (cron or a systemd timer on Linux), alerts by email or Telegram, backups, a restore test, an operations runbook.
- **Done when:** it runs unattended for 7 days, alerts you when something fails, and a restore test passes.

## Phase 10: Continuous improvement

Data-quality audits, model drift checks, strategy reviews, security reviews, and the Pakistan regulatory change log.

## Separate track: Pakistan regulatory and tax verification

Not code. About 3 to 6 hours of reading primary sources (PVARA, State Bank of Pakistan, FBR, the legislation itself) and recording the date checked. Do it before Phase 8 and before any real-money step. Personal research is kept separate from regulated commercial services. Tax and reporting questions need a qualified Pakistani adviser.

## Live trading

Not planned. If it is ever considered, it needs a separate decision, a security review, a segregated account, order and loss limits, a kill switch, and legal review. See `src/cio/core/safety.py`.
