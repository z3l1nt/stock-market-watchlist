# Final Review Fix Report

Date: 2026-07-20

## Outcome

All blocking findings in `final-review-findings.md` were addressed. Scheduled
automation now evaluates the 09:00 Halifax minute against the XNYS session
calendar and skips weekends and exchange holidays. Manual reports may still use
the explicit `closed` status. Publication validates report semantics and
provenance before rendering, and an invalid candidate cannot replace an existing
valid report.

## Fixes

- Added pre-publication validation for report date/freshness, market freshness,
  explicit `normal`/`degraded`/`closed` semantics, focus uniqueness and size,
  vetoes, stock/score identity, the fixed normal watchlist, evidence provenance,
  event provenance, and genuine conflicts.
- Preserved the atomic candidate-render/validate/replace path. Missing,
  malformed, stale, or semantically invalid prepared JSON now fails without
  rewriting its date or overwriting a valid report. Recoverable provider and
  verifier outages retain the explicit degraded path.
- Corrected OpenCLI to
  `yahoo-finance quote SYMBOL -f json` and added an exact argv/structured JSON
  contract test.
- Excluded ETFs, funds, preferreds, warrants, rights, units, test issues, and
  blank-check/SPAC identities before common-stock/ADR eligibility.
- Corrected `100/100/101` conflict grouping and rendered both differing sources'
  safe URLs, backends, observed/retrieved timestamps, likely cause, adopted
  convention, score impact, and accurate confidence-impact wording.
- Enforced Alpha defaults of one second between reservations and at most 25
  requests per day, including construction from `Settings`.
- Narrowed trade-directive detection so neutral research phrases such as
  `competitive position`, `capital allocation`, and Chinese product-allocation
  language remain valid while actionable trading instructions remain blocked.
- Updated README, operations/automation guidance, specification, plan, and
  project memory for the final holiday-skip and publication contracts.

## RED/GREEN Evidence

Each production behavior was introduced after a focused failing test:

- Schedule timezone/minute tests initially failed three cases; calendar fix:
  `9 passed`.
- Exact OpenCLI argv test initially observed the old `yahoo quote ... --json`;
  corrected contract test passed.
- Mixed security-classification fixture initially admitted eight excluded
  instruments; provider suite: `13 passed`.
- `100/100/101` initially selected two equal values; corrected grouping test
  passed.
- Conflict UI test initially lacked both source URLs/provenance; report suite:
  `7 passed` at the behavior-fix checkpoint.
- Alpha defaults initially used a zero-second interval and lacked
  `from_settings`; Alpha/verification suite: `19 passed`.
- Neutral research phrases initially triggered the directive guard; research
  suite: `13 passed`.
- Explicit status tests initially lacked the model field and then rejected four
  missing semantic invariants; model/config and publication tests passed after
  the fixes.
- Invalid publication cases initially overwrote or accepted at least one bad
  candidate (including a case-insensitive duplicate); all non-overwrite cases
  passed after domain validation.
- Malformed CLI JSON initially returned success through the degraded path; it
  now exits nonzero and preserves the known-good report.
- Scheduled holiday-skip acceptance initially failed against the prior runbook
  wording; docs and acceptance behavior now agree.

## Final Verification

- Changed-module tests: `104 passed in 2.81s`.
- Acceptance tests: `8 passed in 1.23s`.
- Full pytest suite: `121 passed in 2.85s`.
- Ruff: `All checks passed!` for `ruff check src tests`.
- `git diff --check`: passed.
- Representative command-line publication: passed using the real Typer module
  entry point with a validated prepared report. It returned one absolute path
  and generated a 49,831-byte single-file HTML report containing the focus name
  and disclaimer.
- Mobile contract at the 390px-risk boundary: the focused structural test
  passed. It verifies the viewport declaration, universal `box-sizing`, the
  520px mobile breakpoint, table-only horizontal overflow, no page-level hidden
  overflow, and no JavaScript/CDN/external asset dependency.

## OpenCLI Contract Probe

- `opencli --help` succeeded and listed `yahoo-finance`.
- `opencli yahoo-finance --help -f yaml` succeeded and described
  `opencli yahoo-finance quote <symbol> [options]`; JSON is an allowed format.
- `opencli validate yahoo-finance` passed with one command, zero errors, and
  zero warnings.
- Agent Reach `doctor --json` timed out without output in this environment. No
  live quote was requested, and this report makes no live market-data claim.

## Limitations

Chrome headless could not produce trustworthy 390px screenshot evidence in the
managed environment: direct file loading returned `ERR_FILE_NOT_FOUND`, and the
local HTTP capture returned `ERR_CONNECTION_REFUSED`. Those error images were
discarded. The passing 390px structural contract above is the strongest valid
available substitute; no failed browser image is included in the commit.

The worktree virtual-environment interpreter points to a missing uv runtime, so
pytest and the representative CLI were executed with the healthy bundled Python
runtime while loading the worktree's locked site packages. Ruff's worktree
executable ran successfully.

No credentials were read, printed, logged, or committed.

## Files and Commit

Changes cover the publication pipeline/models/CLI, calendar, Alpha/free
providers, research/verifier logic, report template, focused and acceptance
tests, README, operations, specification, plan, and `MEMORY.md`.

Commit subject: `fix: close final review blockers`. The final SHA is supplied in
the handoff because embedding a commit's own SHA in its contents is
self-referential.

## Project Memory

`MEMORY.md` was updated with the durable XNYS scheduled-skip decision, explicit
publication statuses, non-overwrite behavior, and the rule that old report dates
are never rewritten to the current date.

## Residual Contract Fix Wave — 2026-07-22

Two residual publication-boundary findings were fixed after commit `f21227e`.

### Changes

- Moved the narrowed trading-directive expression into the leaf
  `market_watch.guardrails` module. Both `build_horizons()` and recursive
  prepared-report publication validation now reuse the same detector, so every
  string that can reach rendering is checked without a circular import.
- Strengthened unresolved conflicts to require strictly negative score impact,
  optional-but-strictly-negative confidence impact, distinct values, nonblank
  likely cause and adopted convention, complete provenance timestamps/backends,
  and two safe HTTP(S) source URLs.
- Explicit negative confidence impact is now rendered when provided; otherwise
  the report retains the accurate `not automatically adjusted` wording.

### RED/GREEN Evidence

- RED: the real prepared-JSON CLI directive regression and eight invalid
  conflict variants all published successfully and overwrote the known-good
  output: `9 failed` for the expected missing-boundary reason.
- RED: explicit negative confidence-impact rendering was absent: `1 failed`.
- GREEN: directive rejection, all invalid conflict variants, all three neutral
  phrases (`competitive position`, `capital allocation`, and `产品配置`), explicit
  confidence rendering, and the research guard suite: `26 passed in 1.12s`.
- Integration RED: the stricter model exposed the verifier's missing adopted
  convention (`2 failed`), then its legacy assertion (`1 failed`). The verifier
  now records `No source adopted pending resolution`, and the focused changed
  modules pass: `95 passed in 2.54s`.
- Acceptance initially exposed one legacy conflict fixture with no source URL;
  the fixture was made contract-complete without relaxing production validation.

### Final Commands and Results

- Focused changed modules: `95 passed in 2.54s`.
- Acceptance: `8 passed in 1.32s`.
- Full pytest: `134 passed in 3.60s`.
- Ruff: `ruff check src tests` → `All checks passed!`.
- Representative real Typer-module CLI publication with a valid unresolved
  conflict: passed, returned one absolute path, and produced a 51,027-byte HTML
  report containing the disclaimer, adopted convention, and negative score
  impact.
- Mobile single-file structural contract: `1 passed in 0.24s`.
- `git diff --check`: passed before the final report append and is rerun at the
  staging gate.
- Chrome was not retried. The previously documented passing mobile structural
  contract remains the valid 390px substitute because this change only adds
  conditional text to the existing conflict metadata line.

### Memory and Commit

No new durable project decision was learned, so `MEMORY.md` is unchanged in this
wave. Commit subject: `fix: enforce publication research contracts`; the final
SHA is supplied in the handoff.

## Ticker Directive Fix Wave — 2026-07-22

The shared guardrail was extended to cover direct ticker commands without
blacklisting generic financial vocabulary. It now recognizes buy/sell
imperatives only at the start of a sentence or explicit clause boundary, with
objects such as `now`, a ticker-like token, or shares/stock/position. The matcher
explicitly excludes `buy-side` context and continues to allow descriptive or
negated research language.

### RED/GREEN Evidence

- RED: table-driven direct-action cases plus the real prepared-JSON ticker CLI
  regression produced `10 failed, 9 passed`. The failures were the intended
  missing matches for `Buy now`, ticker commands, case/punctuation variants, and
  the ticker CLI path; all neutral examples and the existing shares directive
  retained their expected behavior.
- GREEN: the same unit/CLI set produced `19 passed in 0.32s`.
- Focused guardrail/research/pipeline suite: `77 passed in 2.07s`.

### Final Commands and Results

- Acceptance: `8 passed in 1.25s`.
- Full pytest: `152 passed in 3.45s`.
- Ruff: `ruff check src tests` → `All checks passed!`.
- Representative real Typer-module CLI publication containing the neutral
  phrase `Management allocates capital to R&D`: passed, returned one absolute
  path, and produced a 49,853-byte HTML report containing the escaped phrase and
  disclaimer.
- `AGENTS.md` now ends in exactly one LF byte; its extra EOF blank line was
  removed.
- Pre-commit final-tree whitespace gate:
  `git diff --cached --check b195319` → passed.
- Exact post-commit branch whitespace gate: `git diff --check b195319..HEAD` is
  rerun after the commit and reported in the handoff.

### Memory and Commit

No durable decision changed, so `MEMORY.md` remains unchanged. Commit subject:
`fix: block ticker trading directives`; final SHA is supplied in the handoff.

## Independent Revalidation — 2026-07-22

The retained feature branch was checked again against every blocking item in
`final-review-findings.md`. No remaining production-code gap was reproduced.

- Blocking-module tests: `83 passed in 3.29s`.
- Acceptance tests: `8 passed in 1.43s`.
- Full pytest suite: `152 passed in 4.03s`.
- Ruff: `All checks passed!`.
- Mobile single-file contract: `1 passed in 0.23s`.
- Real `scripts/run_daily.ps1` publication: exit `0`; generated a 49,831-byte
  validated single-file HTML report with UTF-8 generation metadata, the full
  disclaimer, a mobile viewport, and no external script or stylesheet.
- OpenCLI `validate yahoo-finance`: passed with zero errors and zero warnings.
- Agent Reach `doctor --json`: completed successfully. Web, RSS, and OpenCLI
  research channels had active backends; Xueqiu remained unavailable and must
  continue to be treated as a degraded source.
- Exact branch whitespace check against the implementation base passed.

Two failed representative-run attempts were validation-harness issues, not
publication defects: the first mixed Python 3.12 with Python 3.11 native
packages, and the second retained the fixture's old report date. The successful
run used the bundled Python with a compatible site bootstrap and a freshly
dated validated fixture. No credentials were read, printed, logged, or stored.
