# MVP scope and architecture

The smallest system that is genuinely useful. It costs nothing to run and never trades real money.

## In scope

1. Project setup (Phase 1)
2. One real market-data provider: CoinGecko free "Demo" plan
3. Historical collection: top ~250 coins by market cap, 1 year of daily history
4. Local storage in one SQLite file (built into Python), with raw responses kept untouched as JSON files
5. Validation: schema, ranges, duplicates, freshness. Problems are flagged, never silently filled
6. Basic market analysis: returns, volatility, drawdown, simple indicators
7. Screener with configurable filters (market cap, volume, history length). Anything that cannot be checked is shown as "not evaluated"
8. Streamlit dashboard with Market Overview, Screener and Asset Detail. Every page shows source, timestamp, freshness, CoinGecko attribution, and a banner whenever data is mock
9. Data freshness monitoring
10. Logging
11. Automated tests that use a mock provider
12. Basic markdown research report. Unavailable sections are stated, never invented
13. Installation documentation
14. Mock-data mode, always labelled

## Out of scope for the MVP

Derivatives, social sentiment, on-chain analysis at scale, forecasting, backtesting, AI agents, PostgreSQL/Docker/n8n, notifications, and any real-money execution.

## What the MVP can and cannot say

- The screener can only check what one provider supplies. Criteria that need other data (verified contracts, holder concentration, number of exchanges) show "not evaluated". So in the MVP no asset can reach "eligible for human consideration". The best outcome is "further research required".
- One year of history is not enough for serious backtesting, and early backtests would be survivorship-biased (only today's top coins). They will be labelled exploratory.
- Provider data is "provider-reported", not independently verified.

## Architecture: modular monolith

One Python package (`cio`) in one repository. No servers, no microservices.

Data layers. Never skip a layer and never overwrite the raw layer:

1. Raw source data (saved untouched, with collection time)
2. Validated source data
3. Normalized data
4. Derived analytics
5. Research conclusions

Modules are added only when a phase needs them: `providers/`, `validation.py`, `storage.py`, `pipeline.py` and `reporting.py` in Phase 2; `market/` and `dashboard/` in Phase 3; `research/` in Phase 4; `risk/` in Phase 5; and so on.

Rules that apply everywhere: UTC timestamps; assets identified by provider ID (plus contract address when known), never by ticker alone; missing data stays missing; mock data is always labelled.
