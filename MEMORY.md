# Project Memory

## Durable Decisions

- Scheduled runs occur at 09:00 in `America/Halifax` only on XNYS sessions; weekends and XNYS holidays are skipped without publishing or replacing HTML. Manual `closed` reports remain supported when explicitly requested.
- The eligible universe is NYSE, Nasdaq, and NYSE American common stock/ADR with price at least USD 5 and 20-day average dollar volume at least USD 20 million.
- The fixed watchlist is `INTC, OUST, MRVL, SYM, GLW, VRT, NVDA, TSM, SPCX, CGNX, IBM, CBRS`.
- Scoring is exactly 60 quantitative points and 40 fundamentals/events points.
- The approved HTML direction is dashboard-first, responsive, single-file, and Chinese for end users.
- Alpha Vantage MCP is connected through OAuth. The free-plan runtime observed 1 request per second and 25 requests per day; runtime responses override this recorded limit.
- Free bulk data and local cache perform the market-wide screen. Alpha Vantage is reserved for selected candidates and material watchlist changes.
- Agent Reach and OpenCLI are mandatory verification paths for important facts when their runtime backends are available.
- Unresolved source conflicts must show both values/statements, sources, timestamps, likely cause, adopted convention, and score/confidence impact.
- Publication validates `normal`, `degraded`, and `closed` domain semantics before rendering. Invalid or stale prepared input must preserve any existing valid report; an old report date is never rewritten to the current date.

## Operational Notes

- The repository uses a bundled Git executable when Git is absent from PATH.
- Some worktree `.venv` launchers have referenced a missing uv-managed interpreter. The bundled workspace Python can be used for verification when needed.
- Generated reports and caches are untracked under `reports/` and `data/cache/`.

## Security Notes

- Do not store Alpha Vantage API keys or OAuth credentials in this file, project configuration, logs, reports, or Git.
- Record only where a credential is configured: Alpha Vantage is authorized in Codex MCP OAuth storage.

## Current Status

- Tasks 1 through 9 are implemented and independently reviewed.
- All blocking findings in `.superpowers/sdd/final-review-findings.md` are fixed
  and independently revalidated on 2026-07-22; the feature branch is ready for
  local integration.
- Automation creation and branch integration remain. The user chose to retain
  `feature/us-market-automation` until the final revalidation result is reported.
