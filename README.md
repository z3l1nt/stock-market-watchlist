# Stock-market Watchlist

Generate a weekday, mobile-first HTML report for US equity market research. The
report is a single self-contained file, designed for phone reading, and does not
provide trading instructions.

## Quick start

Requirements: Windows PowerShell and Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

Before a normal run, place a prepared report at
`data/cache/daily_report.json`. It must validate as
`market_watch.models.DailyReport`; credentials, OAuth tokens, cookies, and API
keys must never be placed in that file or in the repository.

```powershell
powershell -NoProfile -File scripts/run_daily.ps1
```

The command publishes `reports/YYYY-MM-DD/report.html` using the
`America/Halifax` date. Publication is atomic: a failed or blank candidate does
not replace a previously valid report. Invalid, stale, or semantically
inconsistent prepared input fails without replacing an existing report. A
recoverable provider or verifier outage can publish an explicitly degraded,
nonblank report that identifies the failure without exposing sensitive data.

## Operating model

- The schedule is Monday through Friday at 09:00 in `America/Halifax`.
- Scheduled runs skip XNYS market holidays and weekends; they do not publish a
  simplified scheduled report. Manual `closed` reports remain supported for
  explicit operational use.
- The eligible universe is NYSE, Nasdaq, and NYSE American common stock and ADRs;
  it excludes ETFs, funds, preferred shares, warrants, rights, units, OTC
  securities, and other non-common instruments. Minimum price is USD 5.00 and
  20-day average dollar volume is at least USD 20,000,000.
- The fixed watchlist is `INTC`, `OUST`, `MRVL`, `SYM`, `GLW`, `VRT`, `NVDA`,
  `TSM`, `SPCX`, `CGNX`, `IBM`, and `CBRS`.
- Candidate scores are exactly 60 points quantitative and 40 points
  fundamentals/events.
- Alpha Vantage authorization remains in Codex MCP OAuth storage. Treat 1
  request/second and 25 requests/day as the planning budget; a runtime response
  from the service takes precedence.
- When available, Agent Reach and OpenCLI support cross-checking important facts
  against an independent or primary source.
- Prepared reports declare `normal`, `degraded`, or `closed` publication status.
  Normal reports require the exact fixed watchlist and complete evidence
  provenance; all statuses must match the requested date and freshness rules.

Read [the operations runbook](docs/operations.md) before running the daily job or
creating the local Codex automation.

## Report terminology

The end-user HTML is Chinese. `数据矛盾` identifies an unresolved source conflict;
it must show both values, sources, timestamps, the adopted convention, and the
score or confidence effect. `不构成投资建议` is the required disclaimer: the
report is research information only and is not investment, trading, tax, or legal
advice.

## Verification

The deterministic acceptance suite does not call live market or research
services:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_acceptance.py -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests
```

See the runbook for the five scenarios covered and the separate procedure for a
future live operational run.
