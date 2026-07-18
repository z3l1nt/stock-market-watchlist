# Task 6 Report

## Implemented

- Added `select_focus` to rank eligible `CandidateScore` values by total score,
  confidence, then symbol.
- Vetoed candidates are filtered before ranking; no padding is performed.
- Limits reject booleans, non-integers, and negative integers; zero returns an
  empty list.
- Added coverage for vetoes, insufficient eligible candidates, ordering ties,
  invalid limits, and input preservation.

## Verification

- `python -m pytest tests/test_selection.py -q` — 9 passed
- `python -m pytest -q` — 57 passed
- `ruff check .` — all checks passed
