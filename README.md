# Crypto Intelligence OS (CIO)

A step-by-step toolkit for **researching** cryptocurrencies, understanding risk, and **paper trading** (practice trading with pretend money). It is built to be useful even if you never invest a single rupee.

> **It never trades real money.** Live trading is switched off inside the code, and no setting can switch it on.

**Status:** Phase 1, project foundation. `docs/PROJECT_STATUS.md` says exactly what is implemented, tested and verified.

## What you need

- A Linux computer with internet access
- Python 3.10 or newer and Git (installed in step 1)
- No paid services and no accounts yet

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

Expected: the tests finish with `Ran 39 tests` and `OK`. `cio check` prints this (your Python version may differ):

```text
Crypto Intelligence OS - environment check

[OK]   Python 3.12.3 (3.10 or newer is needed)
[OK]   Settings loaded (environment: development, log level: INFO)
[INFO] Data mode: MOCK - built-in sample data only, never shown as real prices
[OK]   Data folder is writable: data
[OK]   Log folder is writable: logs
[INFO] CoinGecko API key: not set (not needed until Phase 2)
[OK]   Live trading: DISABLED (no setting can enable it)
[INFO] Zero-investment mode: ON

All checks passed. The Phase 1 foundation is working.
```

`pytest` was installed in step 3 and collects the same tests (run `pytest`). The author could only run the `unittest` version before handing this over, so if `pytest` ever disagrees with `unittest`, report it.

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

## Each time you come back

```bash
cd path/to/crypto-intelligence-os
source .venv/bin/activate
cio check
```

Run `cio` commands from the project folder: `cio check` creates the `data/` and `logs/` folders in the folder you are in.

## Settings

Settings live in `.env` (copied from `.env.example`). Every name starts with `CIO_`. A misspelled name is reported as an error instead of being ignored.

| Setting | Default | Meaning |
|---|---|---|
| `CIO_ENV` | `development` | `development`, `test` or `production` (a label for now) |
| `CIO_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. Use `DEBUG` to see more detail in the log |
| `CIO_DATA_MODE` | `mock` | `mock` = sample data, always labelled. `live` = real provider data (needs a key; provider code arrives in Phase 2) |
| `CIO_DATA_DIR` | `data` | Where downloaded data will be stored |
| `CIO_LOG_DIR` | `logs` | Where `cio.log` is written |
| `CIO_COINGECKO_API_KEY` | empty | Free CoinGecko "Demo" key, needed from Phase 2. Keep it only in `.env` |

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
    core/
      config.py          reads and validates settings
      logging_setup.py   logging: UTC times, log file, secrets hidden
      safety.py          hard safety rules (live trading stays off)
      exceptions.py      project-specific errors
  tests/                 automatic tests
```

More folders are added only when a phase needs them.

## Words you will meet

- **Terminal**: the text window where you type commands.
- **Virtual environment (`.venv`)**: a private folder of Python packages for one project.
- **Environment variable / `.env`**: a named setting. `.env` is a file of them. Secrets such as API keys live there.
- **Git commit**: a saved snapshot of your project.
- **Mock data**: made-up sample data for testing. It is always labelled and never shown as real prices.
- **Paper trading**: practice trades with pretend money. Never real.
- **UTC**: one universal time zone used everywhere, so timestamps never get confusing.

## Security basics

- `.env` is listed in `.gitignore`, so Git will not save it. Check with `git status`.
- Never paste keys into chats, screenshots or commits. If one leaks, delete it in the provider's dashboard and create a new one.
- This project needs no wallet, no exchange login and no seed phrase. Never give those to any tool or person.
- Logs hide the keys the program knows about, but also keep keys out of URLs and messages you write yourself.

## Troubleshooting

| What you see | What to do |
|---|---|
| `ensurepip is not available` or `No module named venv` | `sudo apt install python3-venv`, then `rm -rf .venv` and repeat step 2 |
| `command not found: cio` | The virtual environment is off. Run `source .venv/bin/activate`, or use `python -m cio check` |
| `externally-managed-environment` | You are outside the virtual environment. Activate it first (step 2) |
| `pytest: command not found` | Run `pip install -e ".[dev]"` inside the virtual environment, or use `python -m unittest discover -s tests` |
| `requires a different Python` or a version below 3.10 | Your Linux is too old for the default Python. Tell me your distribution and version |
| `Configuration problem: CIO_...: unknown setting` | A name in `.env` is misspelled. Compare it with `.env.example` |
| `[FAIL] Data folder is writable` | You are in a folder you cannot write to. Run from the project folder in your home directory |
| `pip` cannot download packages | Check your internet connection or proxy |

## Next

Phase 2 builds the first data pipeline. Read `docs/ROADMAP.md`.
