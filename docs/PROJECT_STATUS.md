# Project status

Last updated: 2026-10-31 (UTC)

## Status words

- **Implemented**: the code or document exists.
- **Tested**: automated tests or a documented manual check passed. The table says where and when.
- **Verified**: confirmed on your own computer, or with real provider data.

Nothing is called tested or verified unless it was actually run.

## Objective

Crypto Intelligence OS (CIO): a local research, risk and paper-trading toolkit. Research and decision support only. No real-money trading. It must stay useful even if no real money is ever invested.

## Current phase

Phase 1: project foundation. Next: Phase 2, first data pipeline (see `ROADMAP.md`).

## Phase 1 status

| Item | Implemented | Tested | Verified on your machine |
|---|---|---|---|
| Project layout and packaging (`pyproject.toml`, `src/` layout) | Yes | Yes: installed into a fresh virtual environment, the `cio` command ran | Not yet |
| Settings from `.env` (`config.py`) | Yes | Yes: 16 automated tests | Not yet |
| Logging with UTC times and secret redaction (`logging_setup.py`) | Yes | Yes: 9 automated tests | Not yet |
| Safety lock (`safety.py`) | Yes | Yes: 4 automated tests | Not yet |
| Command line: `cio check` (`main.py`) | Yes | Yes: 8 automated tests and a manual run | Not yet |
| Template and Git-ignore guards (`.env.example`, `.gitignore`) | Yes | Yes: 2 automated tests, plus a scratch Git repository where `.env` stayed out of the commit | Not yet |
| Documentation | Yes | Not applicable | Not yet |

**Test evidence:** 39 tests, all passing, run with Python's built-in `unittest` runner on 2026-10-31 in Claude's sandbox (Python 3.12.3, Linux). Command: `python -m unittest discover -s tests`.

## Known limitations

- Not yet run on your computer. Your run of the README steps is the verification.
- `pytest` itself was not run (it was not available in the sandbox). It should collect the same 39 tests.
- `cio check` creates `data/` and `logs/` in the folder you run it from, so run it from the project folder.
- Only tested on Python 3.12. The project asks for 3.10 or newer.

## Known bugs

None known.

## Technical decisions

See `DECISIONS.md`.

## Data providers

CoinGecko free Demo plan is planned for Phase 2. Facts verified on 2026-10-31 are in `DECISIONS.md`. No provider code exists yet.

## Database schema

Not started (Phase 3).

## Security controls in place

- `.env` is ignored by Git (tested)
- API keys are wrapped so they cannot appear in printouts (tested)
- Log output hides known keys, including inside error traces (tested)
- Misspelled settings are rejected, and error messages never print secret values (tested)
- Live trading is a constant that no setting can change (tested)
- No wallet, exchange login or seed phrase is needed or accepted

## Outstanding tasks

1. You: run the README setup on your Linux computer and report what you see
2. You: create a free CoinGecko Demo key (Phase 2). Keep it only in `.env`. Never paste it into a chat
3. Later: Pakistan regulatory and tax verification (separate track)

## Next development step

Phase 2, step 1: read CoinGecko's current documentation, confirm the exact endpoints and response fields, then build the mock provider and its tests before any live call.
