# PRD: Robust Data Parsing & Safety Hardening

## Overview
Existing code across the DNAF project uses unsafe `float()` and `Decimal()` casting on raw API responses. If an API returns `None` or an empty string for a field (e.g., during high load or partial outages), the bot crashes with `TypeError` or `ValueError`, leading to a "FATAL UPDATE ERROR" in the TUI or silent background failures.

## Tasks
- [x] **Task 1: Hardened Float Casting in TUI**
    - Refactor `cli_terminal.py` to use `float(val or 0)` for all position and account fields.
- [x] **Task 2: Hardened Decimal Casting in Monitor Suite**
    - Refactor `dnaf/monitor/shadow.py` and `dnaf/monitor/reconciler.py` to handle `None` values safely using `or 0` before casting.
- [x] **Task 3: Risk Sentinel Hardening**
    - Ensure `dnaf/monitor/risk.py` handles missing equity/margin fields during API delays.
- [x] **Task 4: Audit Verification**
    - Verify no regression in PnL or Delta calculation logic.

## Status Tracking
- 2026-01-29: Hardening tasks completed and verified with existing test suites.
