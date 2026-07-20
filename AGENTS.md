# Project Instructions

## Project

- Name: Stock-market Watchlist
- Purpose: Generate a weekday, mobile-first HTML report for US equity market research.
- Runtime: Python 3.11+ on Windows PowerShell.
- Package: `market_watch` under `src/`.
- Test: `python -m pytest -q`.
- Lint: `python -m ruff check src tests`.

## Required Workflow

- Follow the approved design in `docs/superpowers/specs/2026-07-18-us-market-daily-analysis-design.md`.
- Follow the implementation plan in `docs/superpowers/plans/2026-07-18-us-market-daily-analysis.md`.
- Use TDD for features and bug fixes.
- Keep changes small, focused, and compatible with existing public models.
- Use English for code, comments, filenames, commit messages, README, and technical documentation. The end-user HTML report remains Chinese.

## Data and Research Rules

- Overall score is exactly 60% quantitative and 40% fundamentals/events.
- Cross-check important facts with primary sources, Agent Reach, OpenCLI, or another independent source.
- Preserve source URL, data time, retrieval time, and backend when available.
- Surface unresolved conflicts in the report and reduce confidence; do not silently choose a source.
- Never emit trading instructions. Always state that the report is not investment advice.

## Security

- Never read, print, commit, log, or render API keys, OAuth tokens, cookies, `.env` contents, or private credentials.
- Alpha Vantage credentials stay in Codex MCP OAuth storage.
- Validate external inputs and redact sensitive values from errors and HTML.

## Git and Scope

- Work on `feature/us-market-automation` in the isolated worktree.
- Preserve unrelated user changes.
- Do not use destructive Git commands or force push.
- Commit only task-scoped files after tests and lint pass.

## Completion

- Run targeted tests, the full suite, Ruff, and a representative CLI/report run.
- For report/UI changes, verify a 390px mobile viewport or the strongest available structural substitute.
- Update `MEMORY.md` when a durable project decision, correction, or operational constraint is learned. Never store secret values.

