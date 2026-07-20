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
candidate preserves the prior valid report. Missing or invalid prepared input is
handled as a nonblank degraded report with a recoverable error message.

## Data verification and research controls

Before a live research run, execute:

```powershell
& "$env:USERPROFILE\.agent-reach\agent-reach.ps1" doctor --json
```

Use only channels whose `active_backend` is nonempty. For important securities,
cross-check material facts through Agent Reach and OpenCLI Yahoo Finance/Barchart
or a primary source. Keep the source URL/name, observation timestamp, retrieval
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
`America/Halifax`. On US market holidays or weekends, publish a simplified,
nonblank macro-and-events report rather than inventing market-session data. The
report must state the closure reason and retain the disclaimer.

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
5. Weekend fixture: a nonblank report is published with its closure reason and a
   macro event, without market-session candidates.

Each scenario asserts a concrete output path or visible output and rejects blank
HTML. The expected test result is all acceptance tests passing. Record a live
run separately with its actual output path, data timestamps, active backends, and
any degradation or conflicts; never copy secrets into that record.

### Recorded deterministic result

On 2026-07-20, the five local scenarios and the documentation/security checks
ran successfully: `8 passed in 0.97s`. Their temporary output paths match
`<pytest-temp>/reports/2026-07-17/report.html` for scenarios 1-4 and
`<pytest-temp>/reports/2026-07-18/report.html` for the weekend scenario. No live
network call occurred.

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
Prepare data/cache/daily_report.json and validate it with market_watch.models.DailyReport, then run scripts/run_daily.ps1. Run Agent Reach doctor first and use only nonempty active_backend channels. Filter only NYSE, Nasdaq, and NYSE American common stock and ADRs; exclude ETFs, funds, preferred shares, warrants, rights, units, OTC securities, and other non-common instruments. Require price at least USD 5.00 and 20-day average dollar volume at least USD 20,000,000. Use free bulk data for universe filtering and the 60-point quantitative score, retain the top 20, and serialize Alpha Vantage MCP requests within the 25-per-day budget. Cross-check important facts with OpenCLI and a primary source, then produce the 40-point fundamentals/events score, three horizons, up to five eligible focus names, and all fixed watchlist names. On market holidays or weekends, publish only the simplified macro-and-events report and do not retain session candidates. For conflicts, show both sources, timestamps, differences, adopted convention, and score or confidence impact. Verify that HTML exists and includes a generated time and 不构成投资建议. Notify the user with the report path on success; on failure, notify the concrete error and recovery step.
```

After creation, verify the timezone, Monday-Friday schedule, project identity,
`all_runs` notification policy, local execution/destination, and complete prompt.
