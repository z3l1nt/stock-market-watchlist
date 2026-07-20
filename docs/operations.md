# Operations Runbook

## Scope and safety

This project produces research reports, not trading instructions. Do not commit,
log, render, paste into `daily_report.json`, or otherwise expose API keys, OAuth
tokens, cookies, or private credentials. Alpha Vantage authorization is held in
Codex MCP OAuth storage outside this project.

Every report must show `不构成投资建议`. When independent sources remain in
conflict, label the conflict `数据矛盾` and disclose both values or statements,
source URLs/names, observation and retrieval timestamps, the adopted convention,
the likely cause, and the score or confidence impact.

## Installation

From the project root in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
```

The runtime requires Python 3.11 or newer. If the worktree virtual environment
is unhealthy, repair it with the commands above or set
`MARKET_WATCH_WORKSPACE_PYTHON` to a dependency-complete Python executable. Do
not set that variable to a credential-bearing command or script.

## Prepared input and manual run

The automation prepares `data/cache/daily_report.json`. It must satisfy the
`market_watch.models.DailyReport` contract before the report job starts:

```powershell
.\.venv\Scripts\python.exe -c "from pathlib import Path; from market_watch.models import DailyReport; DailyReport.model_validate_json(Path('data/cache/daily_report.json').read_text(encoding='utf-8')); print('DailyReport validation passed')"
powershell -NoProfile -File scripts/run_daily.ps1
```

The PowerShell entry point resolves the project root itself and prints the
absolute path of the published report. It publishes
`reports/YYYY-MM-DD/report.html`, using `America/Halifax` to determine the date.
The candidate output is validated before atomic publication, so a failed or blank
candidate preserves the prior valid report. Invalid, stale, or semantically
inconsistent prepared input fails before rendering and never replaces the prior
valid report. A recoverable provider or verifier outage may produce an explicitly
`degraded` report with a non-sensitive reason.

Prepared reports use `report_status` with one of three meanings:

- `normal`: an open-session report with no degradation flag, at most five unique
  non-vetoed focus symbols, the exact fixed watchlist, matching stock/score
  symbols, and complete evidence provenance.
- `degraded`: a recoverable partial report with at least one concrete
  `degraded_sources` reason. Empty analysis sections are allowed when upstream
  data is unavailable.
- `closed`: an explicitly requested manual closure report with `market_closed`
  and `closure_reason`; it cannot contain market-session candidates or focus
  symbols. Scheduled automation does not publish this status on closures.

The report date must match the prepared generation date and requested `--as-of`.
For current runs, the prepared report and market snapshot must be no more than
four hours old. Do not reuse an old JSON payload by rewriting its date.

## Data verification and research controls

Before a live research run, execute:

```powershell
& "$env:USERPROFILE\.agent-reach\agent-reach.ps1" doctor --json
```

Use only channels whose `active_backend` is nonempty. For important securities,
cross-check material facts through Agent Reach and OpenCLI Yahoo Finance/Barchart
or a primary source. The installed Yahoo quote contract is
`opencli yahoo-finance quote SYMBOL -f json`. Keep the source URL/name, observation timestamp, retrieval
timestamp, and backend with the evidence. Do not silently select a winner when
sources differ; use the conflict disclosure above and reduce confidence or score
as appropriate.

The fixed watchlist is `INTC, OUST, MRVL, SYM, GLW, VRT, NVDA, TSM, SPCX, CGNX,
IBM, CBRS`. The score is exactly 60 points quantitative and 40 points
fundamentals/events. The daily process takes the top 20 quantitative candidates
into deeper research, reports up to five eligible focus names without padding,
and includes every fixed watchlist symbol.

The eligible universe is NYSE, Nasdaq, and NYSE American common stock and ADRs.
Exclude ETFs, funds, preferred shares, warrants, rights, units, OTC securities,
and other non-common instruments. The minimum price is USD 5.00, and the
20-day average dollar volume must be at least USD 20,000,000.

## Alpha Vantage budget

Use Alpha Vantage through Codex MCP OAuth only. Do not add an API key to code,
environment files, prepared JSON, HTML, logs, or Git. Plan for at most 1 request
per second and 25 requests per day, serialize requests, and reserve the quota for
material watchlist or candidate changes. A runtime rate-limit response overrides
the planning budget and requires the degraded-source disclosure or a safe fallback.

## Schedule and market closures

The intended local Codex cron schedule is Monday through Friday at 09:00 in
`America/Halifax`. Scheduled runs skip XNYS holidays and weekends. The automation
must exit without preparing JSON or publishing/replacing HTML when the local date
is not an XNYS session. A manually prepared `closed` report remains available for
an explicit operator-run macro/event record and must retain the disclaimer.

## Deterministic acceptance exercise

These scenarios use only local fixtures and the existing public pipeline. They do
not call Agent Reach, OpenCLI, Alpha Vantage, market data, or any other network
service. They demonstrate the expected operational behavior; they are not a claim
that a live run occurred.

Run the complete deterministic exercise:

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_acceptance.py -q
```

The suite records these five scenarios:

1. Normal fixture: a complete, nonblank HTML report is published at the requested
   `reports/YYYY-MM-DD/report.html` path.
2. Alpha Vantage disabled: a nonblank fallback/degraded report is published and
   displays the `数据源降级` banner with the recoverable reason.
3. Conflicting close fixtures: the HTML displays `数据矛盾`, both sources, and a
   negative score impact.
4. Three eligible candidates: the HTML contains exactly the three fixture symbols
   and does not pad the ranking to five.
5. Schedule fixture: weekends and XNYS holidays are skipped and the runbook does
   not instruct the automation to publish a simplified scheduled report.

Each scenario asserts a concrete output path or visible output and rejects blank
HTML. The expected test result is all acceptance tests passing. Record a live
run separately with its actual output path, data timestamps, active backends, and
any degradation or conflicts; never copy secrets into that record.

### Recorded deterministic result

The final release gate records the fresh acceptance-test count and duration in
`.superpowers/sdd/final-fix-report.md`. Scenarios 1-4 publish only to temporary
test directories; scenario 5 verifies skip behavior and does not publish a
closure report. No live market-data response is implied by these fixtures.

The worktree's `.venv` launcher referenced a moved uv interpreter during that
verification. The following recovery command used a healthy Python 3.11 together
with the worktree's already installed packages; after repairing `.venv`, use the
standard command above instead:

```powershell
$runner = "$env:USERPROFILE\.local\bin\python3.11.exe"
& $runner -c "import site; site.addsitedir(r'.venv\Lib\site-packages'); import pytest; raise SystemExit(pytest.main(['tests/test_acceptance.py', '-q']))"
```

## Final checks

Before releasing an operational change, run:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests
git diff --check
```

For the mobile report, inspect a 390px viewport when a browser runtime is
available. Confirm that page-level horizontal overflow is absent; the dense
ranking table may scroll only inside its own container.

## Local Codex automation specification

This task does not create the automation. The root controller must create it only
after confirming that no duplicate exists, then inspect it with the automation
view command. Use these exact settings:

```text
name: 美股工作日晨报
kind: cron
status: active
executionEnvironment: local
destination: local
project: current Stock-market Watchlist project
schedule: Monday-Friday 09:00, America/Halifax
notificationPolicy: all_runs
```

Use this prompt for the automation:

```text
Convert the invocation time to America/Halifax and check the XNYS calendar before doing research. If the date is a weekend or XNYS holiday, exit successfully without preparing data/cache/daily_report.json and without publishing or replacing HTML; notify the user that the scheduled run was skipped. Otherwise prepare data/cache/daily_report.json with report_status normal and validate it with market_watch.models.DailyReport, then run scripts/run_daily.ps1. Run Agent Reach doctor first and use only nonempty active_backend channels. Filter only NYSE, Nasdaq, and NYSE American common stock and ADRs; exclude ETFs, funds, preferred shares, warrants, rights, units, test issues, blank-check/SPAC identities, OTC securities, and other non-common instruments. Require price at least USD 5.00 and 20-day average dollar volume at least USD 20,000,000. Use free bulk data for universe filtering and the 60-point quantitative score, retain the top 20, and serialize Alpha Vantage MCP requests at least one second apart within the 25-per-day budget. Cross-check important facts with OpenCLI yahoo-finance quote SYMBOL -f json and a primary source, then produce the 40-point fundamentals/events score, three horizons, up to five eligible non-vetoed focus names, and all fixed watchlist names. Preserve source URL/name, data time, retrieval time, and backend. For conflicts, show both differing sources, timestamps, likely cause, adopted convention, negative score impact, and accurate confidence impact. Reject stale dates or invalid domain data without replacing an existing report. Verify that HTML exists and includes a generated time and the `disclaimer` footer. Notify the user with the report path on success; on failure, notify the concrete error and recovery step.
```

After creation, verify the timezone, Monday-Friday schedule, project identity,
`all_runs` notification policy, local execution/destination, and complete prompt.
