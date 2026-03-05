# Critical Task List

- [x] Phase 1-7: Foundation & Deployment <!-- id: 1 -->
    - [x] Dashboards & Risk Sentinel <!-- id: 2 -->
    - [x] Atomic Maker-Taker Execution <!-- id: 3 -->
    - [x] VPS Migration & Deployment <!-- id: 4 -->

- [x] Phase 8: Zero-Trust Hardening & Unwind Fix <!-- id: 70 -->
    - [x] Hardened Smart Unwind with retries <!-- id: 71 -->
    - [x] Fix TUI crash on VPS (styled row issue) <!-- id: 72 -->
    - [x] Verify on VPS with live BERA trade <!-- id: 73 -->

- [x] Phase 12: Unified Funding Rate Intelligence (Lite API) <!-- id: 110 -->
    - [x] Create standalone Python verification script for Lite API <!-- id: 111 -->
    - [x] Implement `fetch_lite_funding_rates` in `GRVTClient` <!-- id: 112 -->
    - [x] Integrate periodic polling in `cli_terminal.py` <!-- id: 113 -->
    - [x] Verify APY correctness against GRVT UI <!-- id: 114 -->

- [x] Phase 9: Data Accuracy & History Fixes <!-- id: 80 -->
    - [x] Rename `trades_v1` to `trade_history_v1` in `grvt_client.py` <!-- id: 81 -->
    - [x] Implement cumulative funding logic (`get_funding_payments`) <!-- id: 82 -->
    - [x] Add `net_delta` update to trade closure <!-- id: 83 -->
    - [x] Deploy & Verify on VPS <!-- id: 85 -->

- [x] Phase 10: Real-Time Funding Rate (REST-based) <!-- id: 90 -->
    - [x] Update `get_ticker` to include Mark/Index prices <!-- id: 91 -->
    - [x] Refactor `get_funding_rate` to use instantaneous premium <!-- id: 92 -->
    - [x] Deploy & Verify on VPS <!-- id: 93 -->

- [x] Phase 11: WebSocket Real-Time Funding <!-- id: 100 -->
    - [x] Create `dnaf/connectors/grvt_stream.py` <!-- id: 101 -->
    - [x] Integrate `GRVTStreamManager` with `GRVTClient` <!-- id: 102 -->
    - [x] Create `tests/test_grvt_ws.py` for local verification <!-- id: 103 -->
    - [x] Verify sub-second updates in Monitor mode <!-- id: 104 -->

- [x] Hotfixes (Production Stability) <!-- id: 120 -->
    - [x] Resolve `float()` dict type mismatch in trade analysis <!-- id: 121 -->
    - [x] Fix `NoneType` loop error in History Table formatting <!-- id: 122 -->
    - [x] Normalize cross-exchange funding rates (1h base) <!-- id: 123 -->
    - [x] Fix Hedge Sync bug (skip fills on error) <!-- id: 124 -->
    - [x] Resolve confusing "err" log for X10 Market IDs <!-- id: 125 -->
    - [x] Fix `TradeLogger` context manager error in Unwind logic <!-- id: 126 -->

- [x] Phase 13: Final Audit & Formalization <!-- id: 130 -->
    - [x] Correct attribute-access bug in `ShadowMonitor` <!-- id: 131 -->
    - [x] Audit `DBReconciler` for dictionary-safe access <!-- id: 132 -->
    - [x] Audit `RiskConsolidator` for Lite API compatibility <!-- id: 133 -->
    - [x] Verify cumulative funding exports/logs <!-- id: 134 -->
    - [x] Create detailed README and project documentation <!-- id: 135 -->
- [x] Phase 14: GRVT Funding & Fee Accuracy Correction <!-- id: 140 -->
    - [x] Research cumulative exchange truth fields <!-- id: 141 -->
    - [x] Update `GRVTClient` to bypass SDK filtering <!-- id: 142 -->
    - [x] Refactor terminal UI to use cumulative costs <!-- id: 143 -->
    - [x] Deploy to VPS and verify live data <!-- id: 144 -->
    - [x] Update README and CHANGELOG <!-- id: 145 -->

- [x] Phase 15: Unwind Reliability & Fee Optimization (v1.8.0) <!-- id: 150 -->
    - [x] Harden `ExtendedClient` for explicit read-error handling <!-- id: 151 -->
    - [x] Implement Maker-style (FREE) unwind for GRVT <!-- id: 152 -->
    - [x] Overhaul verification logic to "Pessimistic Mode" <!-- id: 153 -->
    - [x] Verify verification failure states with simulation tests <!-- id: 154 -->

- [x] Phase 16: Telegram Operator (Interactive Bot) <!-- id: 160 -->
    - [x] Create `dnaf/alerts/telegram_bot.py` with Command Handler <!-- id: 161 -->
    - [x] Refactor `execute_atomic_trade` and `execute_hardened_unwind` to `dnaf/core/execution.py` <!-- id: 162 -->
    - [x] Implement path: `/status`, `/trade`, `/rates`, and `/close` <!-- id: 163 -->
    - [x] Logic: Include Net Funding Calculation in `/trade` confirmation <!-- id: 164 -->
    - [x] UI: Add Top-5 Opps display in `/rates` <!-- id: 165 -->
    - [x] Verify execution via Telegram on VPS <!-- id: 166 -->

- [x] Phase 17-21: Bot UI Polish & Logic Audit <!-- id: 170 -->
    - [x] Group matching assets in `/status` output <!-- id: 171 -->
    - [x] Audit `/rates` sorting logic for high-APY assets <!-- id: 172 -->
    - [x] Update TUI Monitor Screen to display absolute net APY <!-- id: 173 -->
    - [x] Deploy & Verify on VPS <!-- id: 174 -->

- [x] Phase 22: Pre-Flight Execution Verification (Doctor Mode) <!-- id: 220 -->
    - [x] Create `doctor.py` for pre-flight checks <!-- id: 221 -->
    - [x] Verify `/trade` and `/close` simulation logic <!-- id: 222 -->
    - [x] Sync `doctor.py` to VPS and verify health <!-- id: 223 -->

- [x] Phase 23: Final VPS Service Synchronization <!-- id: 230 -->
    - [x] Restart DNAF Terminal on VPS and verify uptime <!-- id: 231 -->

- [x] Phase 24: Unwind Notification Fix <!-- id: 240 -->
    - [x] Implement `execute_bot_unwind` wrapper with completion notice <!-- id: 241 -->
    - [x] Update callback handler to use the new wrapper <!-- id: 242 -->
    - [x] Deploy & Verify on VPS <!-- id: 243 -->
