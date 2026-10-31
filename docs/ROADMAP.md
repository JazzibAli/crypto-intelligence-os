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

## Phase 1: Project foundation (delivered; waiting for your verification)

- **Features:** project layout, virtual environment, dependency file, settings from `.env`, logging with UTC times and secret redaction, safety lock, `cio check`, tests, docs.
- **Depends on:** Linux, Python 3.10+, Git.
- **Decisions:** standard library first (Pydantic arrives in Phase 2); tests written so they run with plain `unittest` and with `pytest`.
- **Tests:** settings, logging, safety rules, command line, template files.
- **Done when:** the tests pass on your machine, `cio check` shows no `[FAIL]`, and your first Git commit exists without `.env` in it.

## Phase 2: First data pipeline (CoinGecko free Demo plan)

- **Features:** list of the top ~250 coins; 1-year daily history; raw JSON saved untouched with timestamps; validation (schema, ranges, duplicates, freshness); normalization; retry with backoff; throttling; mock provider; freshness checks.
- **Depends on:** Phase 1 and a free CoinGecko Demo key (stored only in `.env`).
- **Decisions:** HTTP library; Pydantic for response validation; provider coin ID as the stable asset ID; first step is reading CoinGecko's documentation to confirm the exact endpoints and fields. Nothing is assumed.
- **Tests:** mock provider; bad responses (missing fields, negative prices, duplicates, stale data, HTTP 429 and 500).
- **Done when:** a backfill that you run stores data; running it again does not duplicate anything; failures are logged and visible.
- **Risks:** 10,000 calls a month on the free plan; provider changes; attribution rules.

## Phase 3: Database, dashboard, screener

- **Features:** DuckDB schema (assets, observations, daily history, source registry, data-quality results); Market Overview; Screener with configurable filters and "not evaluated" for missing data; Asset Detail; freshness badges; CoinGecko attribution; markdown research report.
- **Depends on:** Phase 2 data. Adds DuckDB, pandas and Streamlit.
- **Tests:** schema and migration, screener logic, report generation, dashboard smoke test.
- **Done when:** the dashboard shows stored data with source, timestamp and freshness, and mock data is clearly labelled.

## Phase 4: Research modules (each one separate and tested)

Order: technical indicators (needs no new data), then tokenomics fields from the provider, then macro data (FRED, free key), then on-chain for one network, then news from official sources and RSS.

- **Done when:** each module returns structured output with evidence references and a list of missing information.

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
