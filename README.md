# Crypto Intelligence OS (CIO)

A step-by-step toolkit for **researching** cryptocurrencies, understanding risk, and **paper trading** (practice trading with pretend money). It is built to be useful even if you never invest a single rupee.

> **It never trades real money.** Live trading is switched off inside the code, and no setting can switch it on.

**Status:** Phase 4b (tokenomics), on top of technical indicators (4a), the dashboard (3b), screener and reports (3a) and the data pipeline (2). `docs/PROJECT_STATUS.md` says exactly what is implemented, tested and verified.

## What you need

- A Linux computer with internet access
- Python 3.10 or newer and Git (installed in step 1)
- No paid services. Real market data (Phase 2) needs a free CoinGecko account

## Setup (about 10 minutes)

Open a terminal in the folder where you unzipped the project.

**1. Install the tools (once).** Ubuntu, Debian, Linux Mint:

```bash
sudo apt update
sudo apt install -y python3 python3-venv git
```

Fedora: `sudo dnf install python3 git`. Arch: `sudo pacman -S python git`.

Check the Python version. It must say 3.10 or higher:

```bash
python3 --version
```

**2. Create a virtual environment and switch it on.** A virtual environment is a private folder for this project's Python packages, so nothing else on your computer is touched.

```bash
python3 -m venv .venv
source .venv/bin/activate
```

Your prompt now starts with `(.venv)`.

**3. Install the project.**

```bash
pip install -e ".[dev]"
```

**4. Create your settings file.**

```bash
cp .env.example .env
```

**5. Verify that everything works.**

```bash
python -m unittest discover -s tests
cio check
```

Expected: the tests finish with `Ran 320 tests` and `OK`, and `cio check` ends with `All checks passed.` `pytest` was installed in step 3 and collects the same tests (run `pytest`). The author could only run the `unittest` version before handing this over, so if `pytest` ever disagrees with `unittest`, report it.

**6. Save your work with Git.** A commit is a saved snapshot you can return to.

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
git init -b main
git add .
git status
git commit -m "Phase 1: project foundation"
```

Look at the `git status` list before committing: **`.env` must not appear in it.** If it does, stop and ask for help.

## Phase 2: collecting data

Run all `cio` commands from the project folder, with the virtual environment switched on (`source .venv/bin/activate`).

### Try it with sample data first (no account, no internet)

```bash
cio ingest
cio status
cio top
```

This uses **mock data**: made-up coins called `mock-coin-001` and so on. It is for testing and learning. Every screen says it is mock data, and it is stored in `data/mock/`, away from real data.

### Then use real data from CoinGecko

1. Create a free account at <https://www.coingecko.com/en/api/pricing>, then open the Developer Dashboard (<https://www.coingecko.com/en/developers/dashboard>) and click **+ Add New Key**. Choose the free **Demo** plan.
2. Put the key in your settings file. Open it with `nano .env`, set these two lines, and save (Ctrl+O, Enter, Ctrl+X):

```text
CIO_DATA_MODE=live
CIO_COINGECKO_API_KEY=paste-your-key-here
```

   Never paste the key into a chat, a screenshot or Git.
3. Do a **small test run first**. It uses about 6 of your monthly calls:

```bash
cio ingest --top 20 --history-top 5
cio status
cio top
```

4. If that looks right, run the full collection (about 251 calls, roughly 9 minutes at the default speed):

```bash
cio ingest
```

Real data is stored in `data/live/`. Every response is also saved untouched under `data/live/raw/`, so any number can be traced back to what CoinGecko actually sent. Never edit those files.

### Mind your monthly allowance

The free plan allows 10,000 calls a month. Each run uses 1 call for the market list plus 1 call for every asset whose history is not up to date. The first run fetches a year of history. After that, a run only fetches the missing days, but it still needs one call per asset on each new day.

| How you run it | Calls per month (about) |
|---|---|
| `cio ingest` once a week, 250 assets | 1,300 |
| `cio ingest` every day, 250 assets | 7,500 |
| `cio ingest --history-top 50` every day | 1,500 |

`cio status` shows how many calls this tool has counted this month. Runs also stop by themselves after `--max-calls` calls (default 300).

### The commands

| Command | What it does |
|---|---|
| `cio ingest` | Fetch the market list and daily history, check it, store it |
| `cio ingest --top 50` | Only the top 50 assets |
| `cio ingest --history-top 20` | History for only the top 20 |
| `cio ingest --skip-history` | Only the market snapshot (1 call) |
| `cio ingest --days 90` | Days of history on the first run (default 365, the free-plan maximum) |
| `cio ingest --max-calls 100` | Stop after 100 calls in this run |
| `cio status` | How fresh is the stored data? Problems in the last run? |
| `cio top --n 10` | The newest market snapshot, largest first |
| `cio screen` | Check every asset against simple, configurable rules |
| `cio screen --outcome reject` | Show only rejected assets (also `further_research_required`) |
| `cio report ASSET_ID` | A 20-section research report for one asset |
| `cio indicators ASSET_ID` | Moving averages, RSI, MACD, Bollinger bands and more for one asset |
| `cio tokenomics ASSET_ID` | Supply, dilution, implied supply growth and the unlocks you entered |
| `cio unlock add ASSET_ID --date D --amount N --source URL` | Record a token unlock you found (source required) |
| `cio unlock list` / `cio unlock remove ID` | Show or delete unlock entries |
| `cio dashboard` | Write the dashboard pages (open `index.html` in a browser) |
| `cio dashboard --open --asset-pages 20` | Same, open the browser, only 20 asset pages |

### What the quality words mean

- **ok**: no problems found.
- **flagged**: something was missing or looked wrong (for example a missing market cap). The odd value is stored as *missing*, never replaced with a guess.
- **stale**: the provider's own data was old when we received it.

Every problem is written to the database (`data_issues`) and the log file. Provider data is **provider-reported**: this tool checks it for internal consistency, not for truth.

## Phase 3a: screening and reports

These commands work on whatever data you have collected (sample data is fine).

```bash
cio screen
cio screen --min-market-cap 100M --limit 10
cio report mock-coin-001
cio report mock-coin-001 --save
```

### What `cio screen` does

It checks every asset in the newest snapshot against a few simple rules and shows, for each check, whether it **passed**, **failed**, or was **not evaluated**. Missing information is never counted as a pass.

| Outcome | Meaning |
|---|---|
| `reject` | At least one check failed. One failure is enough, however much else passed |
| `research` (further research required) | Every check we could make passed, but some checks cannot be made yet |
| `eligible` | Every check passed and none was left unchecked. **Not possible yet**, and it would never mean "buy" |

The checks we can make today: market cap, 24-hour volume, days of history, and whether the data is fresh with a usable price. Three checks have no data source yet and always show as not evaluated: contract verified and audited, holder concentration, and listing on at least two reputable exchanges.

The default thresholds ($50M market cap, $1M volume, 180 days) are **experimental starting points, not investment rules**. Change them with `--min-market-cap`, `--min-volume` and `--min-history-days`. Amounts understand `K`, `M` and `B`, for example `250K`, `50M`, `1.5B`. Putting an asset on a watchlist is your decision, not the screener's.

### What `cio report ASSET_ID` does

It writes a 20-section research report for one asset: the screen result, market numbers, supply numbers, price history statistics (changes, largest fall, volatility, best and worst day), data problems, and the raw files behind every number. Sections we have no data for say **"Not available yet"** and name what is missing. It gives no score, no forecast and no recommendation. Use the asset ID shown by `cio top`. `--save` also saves the report in `data/<mode>/reports/`.

## Phase 3b: the dashboard

```bash
cio dashboard
```

This writes a small website to `data/<mode>/dashboard/` (for example `data/mock/dashboard/`). It prints the path of `index.html`. Open it in your browser by double-clicking the file, or with `xdg-open` and that path, or run `cio dashboard --open`.

- **Overview page**: how fresh the data is, totals for the assets collected, the ten largest assets, the screener results for every asset, and the data problems from the last run.
- **One page per asset** (the 100 largest by default; change with `--asset-pages`): key numbers, a daily price chart, and the full 20-section report.
- Screener thresholds can be changed here too: `cio dashboard --min-market-cap 100M`.

Things to know:

- The pages are **static files**. "FRESH" and "STALE" are measured at the moment the pages were made, and the footer says so. Run `cio dashboard` again after `cio ingest` to refresh them.
- They contain **no JavaScript and load nothing from the internet**, so they work offline and cannot run code. The pages carry a MOCK DATA or LIVE DATA banner, and live pages show CoinGecko's attribution.
- They are not interactive: you cannot sort or filter in the browser yet. Use `cio screen` options for that.
- The dashboard folder is rebuilt each time. Do not keep your own files in it.

## Phase 4a: technical indicators

```bash
cio indicators mock-coin-001
```

This prints moving averages (20, 50 and 200 days), whether the 50-day average is above or below the 200-day one and when they last crossed, RSI, MACD, Bollinger bands, 30-day volatility, where the price sits in its 90-day and full range, and today's volume compared with its 30-day average. The same readings appear in **section 4 of every report**. On the dashboard, asset charts also draw the 50-day (dashed) and 200-day (dotted) averages, and the overview has a **market breadth** block: how many assets are above their averages.

Read these carefully:

- They **describe the past**. They are not signals, and nothing here shows that they work. Testing whether any indicator is useful is planned for Phase 7. Technical analysis alone cannot show that an asset is a good investment.
- Indicators are calculated only on the **latest unbroken stretch** of daily data. If a day is missing, they start again after the gap instead of guessing. The report says how many days were used.
- With the free data (one year, one price per day) **average true range and support or resistance levels cannot be calculated**: they need each day's high and low.
- RSI above 70 or below 30 are conventions, not tested rules. Other programs may show slightly different values because they start their averages in slightly different ways.

## Phase 4b: tokenomics and the unlock calendar

```bash
cio tokenomics mock-coin-001
cio unlock add mock-coin-001 --date 2026-12-31 --amount 5M --source https://example.com/page --note "team tokens"
cio unlock list
cio unlock remove 1
```

`cio tokenomics` shows, and **section 6 of every report** includes:

- **Supply figures** (circulating, total, maximum, fully diluted valuation) exactly as the provider reports them, and ratios such as how much of the supply is not circulating yet and how many times larger the fully diluted valuation is than the market cap.
- **Supply growth**, calculated from the stored history as market cap divided by price for each day. This is **implied, not reported**: the free plan has no historical supply. It is an indicator of new tokens entering circulation (or burns), not proof.
- **Token unlocks you entered**: this tool has no automatic unlock source, so you type in what you find. Every entry needs a **source** (a web address, which is only recorded, never opened) and is always shown as **user-entered, unverified**. For each unlock the report shows its size compared with the circulating supply, its value at today's price, and how it compares with the market cap and with a day's trading volume.
- A plain list of what is **not available**: team and insider allocations, vesting schedules, treasury holdings, staking emissions, burns and buybacks, governance rights, utility.

Read these carefully:

- **No unlock entries is not evidence that no unlocks exist.** It only means nobody has typed any in.
- Unlocked tokens are not necessarily sold. The numbers show scale, not selling.
- The dashboard overview lists the unlocks you entered for the next 90 days.
- The first time you run any command after updating, the database upgrades itself from version 1 to version 2 (this adds the unlock table). Your data is kept.

## Each time you come back

```bash
cd path/to/crypto-intelligence-os
source .venv/bin/activate
cio status
```

## Settings

Settings live in `.env` (copied from `.env.example`). Every name starts with `CIO_`. A misspelled name is reported as an error instead of being ignored.

| Setting | Default | Meaning |
|---|---|---|
| `CIO_ENV` | `development` | `development`, `test` or `production` (a label for now) |
| `CIO_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. The log file records this level. The screen shows only warnings, unless you choose `DEBUG` |
| `CIO_DATA_MODE` | `mock` | `mock` = made-up sample data, always labelled. `live` = real CoinGecko data (needs a key) |
| `CIO_COINGECKO_API_KEY` | empty | Your free CoinGecko "Demo" key. Keep it only in `.env` |
| `CIO_COINGECKO_CALLS_PER_MINUTE` | `30` | How fast we call CoinGecko (1 to 100). Lower it if you see rate-limit messages |
| `CIO_DATA_DIR` | `data` | Where data is stored (`data/mock` and `data/live`) |
| `CIO_LOG_DIR` | `logs` | Where `cio.log` is written |

There is deliberately **no** setting for live trading.

## Project layout

```text
crypto-intelligence-os/
  README.md              this file
  pyproject.toml         project description and dependencies
  .env.example           template for your settings (copy it to .env)
  .gitignore             files Git must never save (secrets, data, logs)
  docs/                  roadmap, MVP scope, risks, decisions, status
  src/cio/
    main.py              the `cio` command
    pipeline.py          one ingestion run: fetch, save raw, check, store
    validation.py        checks and cleans provider data; records every problem
    storage.py           raw file archive and the SQLite database
    reporting.py         the text shown by `cio status`, `cio top`, `cio screen` and run reports
    screener.py          the screening checks and outcomes
    dashboard.py         writes the dashboard HTML pages
    charts.py            the price chart (drawn as SVG)
    markdown_lite.py     turns the report's Markdown into safe HTML
    report.py            the 20-section asset research report
    analytics.py         price-history calculations (returns, largest fall, volatility)
    indicators.py        indicator maths (moving averages, RSI, MACD, bands), each checkable by hand
    technical.py         applies the indicators to one asset; market breadth
    tokenomics.py        supply, dilution, implied supply growth, unlock calendar maths
    formatting.py        money, price, percent and age as readable text
    records.py           the data shapes shared by all parts
    providers/
      base.py            what every data provider must offer
      mock.py            made-up sample data
      coingecko.py       the real CoinGecko provider
    core/
      config.py          reads and validates settings
      logging_setup.py   logging: UTC times, log file, secrets hidden
      safety.py          hard safety rules (live trading stays off)
      timeutil.py        UTC time helpers
      exceptions.py      project-specific errors
  tests/                 automatic tests
  data/                  created when you run `cio ingest` (never saved in Git)
```

## Words you will meet

- **Terminal**: the text window where you type commands.
- **Virtual environment (`.venv`)**: a private folder of Python packages for one project.
- **Environment variable / `.env`**: a named setting. `.env` is a file of them. Secrets such as API keys live there.
- **Git commit**: a saved snapshot of your project.
- **API and API key**: an API is how programs ask a service for data. The key is your personal password for it.
- **Rate limit**: how many requests a service allows per minute or month. Going over gets you blocked for a while.
- **Raw data**: the exact response the provider sent. We keep it untouched so numbers can be traced.
- **Snapshot**: all assets' numbers at one moment. Each run adds a new one.
- **SQLite**: a small database stored in one file. It comes with Python.
- **Mock data**: made-up sample data for testing. It is always labelled and never shown as real prices.
- **Stale**: older than it should be.
- **Screener**: a set of simple pass/fail checks. It narrows the list; it does not pick winners.
- **Not evaluated**: a check we could not make. Unknown is not the same as fine.
- **Volatility**: how much the price jumps around from day to day.
- **Moving average**: the average price over the last N days. It smooths out day-to-day noise.
- **RSI**: a number from 0 to 100 that compares recent gains with recent losses.
- **MACD**: the gap between a fast and a slow moving average, and a smoothed version of that gap.
- **Bollinger bands**: a band around the 20-day average, two standard deviations wide.
- **Circulating, total and maximum supply**: tokens in circulation now, tokens that exist, and the most that will ever exist.
- **Fully diluted valuation (FDV)**: the price times the maximum supply. What the market cap would be if every token circulated.
- **Dilution**: more tokens entering circulation, which spreads the same value over more tokens.
- **Token unlock / vesting**: a date when locked tokens (for example team or investor tokens) become free to move.
- **Breadth**: how many assets, out of all, are doing something (for example, trading above their 50-day average).
- **Drawdown**: how far the price fell from an earlier high.
- **Paper trading**: practice trades with pretend money. Never real.
- **UTC**: one universal time zone used everywhere, so timestamps never get confusing.

## Security basics

- `.env` is listed in `.gitignore`, so Git will not save it. Check with `git status`.
- The CoinGecko key is sent in a request header, never in the web address, and it is hidden in logs and error messages.
- Never paste keys into chats, screenshots or commits. If one leaks, delete it in the provider's dashboard and create a new one.
- This project needs no wallet, no exchange login and no seed phrase. Never give those to any tool or person.

## Troubleshooting

| What you see | What to do |
|---|---|
| `ensurepip is not available` or `No module named venv` | `sudo apt install python3-venv`, then `rm -rf .venv` and repeat step 2 |
| `command not found: cio` | The virtual environment is off. Run `source .venv/bin/activate`, or use `python -m cio check` |
| `externally-managed-environment` | You are outside the virtual environment. Activate it first (step 2) |
| `pytest: command not found` | Run `pip install -e ".[dev]"` inside the virtual environment, or use `python -m unittest discover -s tests` |
| `requires a different Python` or a version below 3.10 | Your Linux is too old for the default Python. Tell me your distribution and version |
| `Configuration problem: CIO_...: unknown setting` | A name in `.env` is misspelled. Compare it with `.env.example` |
| `'live' needs CIO_COINGECKO_API_KEY` | You set `CIO_DATA_MODE=live` but no key. Add the key, or set the mode back to `mock` |
| `CoinGecko rejected the API key (HTTP 401)` | The key is wrong or is not a Demo key. Check `.env`: no quotes, no spaces, saved |
| `HTTP 429` or `gave up after 5 attempts` | Too many requests. Wait a few minutes, lower `CIO_COINGECKO_CALLS_PER_MINUTE`, run `cio ingest` again |
| `HTTP 403` | CoinGecko or your network blocked the request. Try again later or on another network, and tell me what you see |
| `network problem` | Check your internet connection |
| Run status `partial` | Some assets failed or the call limit was reached. Run `cio ingest` again: it only fetches what is missing |
| `cio status` shows `[STALE]` | The data is old. Run `cio ingest` |
| `[FAIL] Data folder is writable` | You are in a folder you cannot write to. Run from the project folder in your home directory |
| `pip` cannot download packages | Check your internet connection or proxy |

## Next

Phase 4c adds macroeconomic data. Read `docs/ROADMAP.md`.
