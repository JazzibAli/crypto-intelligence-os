# Risk register

L = likelihood, I = impact (Low / Medium / High).

| # | Risk | L | I | Mitigation |
|---|---|---|---|---|
| R1 | Scope grows faster than a beginner can finish | High | High | Phase gates; MVP first; each department waits for the one before it |
| R2 | Free-tier limits (10,000 calls a month, 1 year of history) | High | Medium | Cache raw responses; about 250 assets; second source later |
| R3 | Survivorship bias makes backtests look better than reality | High | Medium | Label results exploratory; make no strategy claims |
| R4 | Provider outage, change or terms change | Medium | Medium | Raw archive; mock mode; provider health checks; attribution |
| R5 | Bad or missing data used silently | Medium | High | Validation; "not evaluated" instead of neutral scores; stale data blocks decisions |
| R6 | API key leaks | Medium | Medium | `.env` ignored by Git; log redaction; rotate keys; never paste keys in chats |
| R7 | Scams and phishing aimed at beginners (fake bots, airdrops, "signals") | Medium | High | No wallet connections; no keys shared; verify domains; no trading signals from strangers |
| R8 | Research output used to risk money needed for living costs | Medium | High | Zero-investment mode by default; "eligible" never means "buy"; safety lock in code |
| R9 | Regulatory or tax misunderstanding in Pakistan | Medium | High | Verify primary sources first; adviser for tax; keep personal research separate from commercial services |
| R10 | Untested code mistaken for working code | Medium | Medium | Status vocabulary (implemented, tested, verified); tests; run it yourself |
| R11 | Dependency vulnerabilities or supply-chain problems | Low | Medium | Very few dependencies; version ranges; `pip-audit` from Phase 2 |
| R12 | Data or work lost | Low | Medium | Git for code; backups and a restore test in Phase 9 |
| R13 | Prompt injection through news or documents (Phase 6) | Medium | High | Treat all retrieved text as untrusted; agents get no keys or tools; schema validation |
| R14 | Effort exceeds available time or energy | Medium | Medium | Estimates are ranges; every phase is useful alone; pause at any gate |
| R15 | Repeated full runs use up the free monthly call allowance | Medium | Medium | Only missing days are fetched; per-run call limit (default 300); `cio status` counts calls; the README gives monthly costs |
| R16 | The live provider behaves differently from its documentation | Medium | Medium | Everything is validated and flagged; raw responses are kept; first run is a small test; report what you see |
| R17 | A screen result or report is read as advice to buy | Medium | High | Wording says outcomes are not recommendations; "eligible" is unreachable until more checks exist; reports carry a not-advice line; no scores; "doing nothing is always valid" |
| R18 | A static dashboard is opened long after it was made and looks current | Medium | Medium | Generation time is printed on every page, freshness is labelled as of that moment, and the footer says to regenerate |
| R19 | Indicators are read as predictions or trading signals | Medium | High | Every place they appear says they describe the past, are not signals, and are untested; no buy or sell wording; section 14 gives no score |
| R20 | A typed-in unlock entry is wrong, or is read as verified | Medium | Medium | A source is required and shown; status is always user-entered, unverified; entries can be removed |
| R21 | Implied supply growth misleads (provider method changes, rounding) | Medium | Medium | Labelled implied; windows need exact days; described as an indicator, not proof |
