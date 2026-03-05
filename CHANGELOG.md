# Changelog

All notable changes to the DNAF project will be documented in this file.

## [1.9.0] - 2026-02-01
### Added
- **Interactive Telegram Operator**: Support for `/status`, `/rates`, `/trade`, and `/close` commands.
- **Shared Execution Engine**: Created `ExecutionManager` to centralize all trading logic.
- **Pre-trade Funding Analysis**: `/trade` commands now show estimated Net APY before confirmation.
- **Ranked Opportunities**: `/rates` command displays Top-5 funding arbitrage pairs.

## [1.8.1] - 2026-01-29
### Changed
- **API Robustness**: Added defensive type casting for prices and PnL fields to resolve `NoneType` update errors.
- **Log Management**: Persistent file logging at `/tmp/dnaf_terminal.log`.

## [1.7.0] - 2026-01-27
### Added
- **Unwind Hardening Suite**: Implemented 3-layer safety net for manual position closure (Pre-flight, Retries, Verification).
- **Pre-flight Health Check**: New `UnwindVerifyDialog` TUI modal that probes both GRVT and Extended APIs in real-time before execution.
- **Mandatory Position Verification**: Post-unwind check that polls live positions to confirm zero balance before marking trades as `COMPLETE`.
- **Failure Simulation Tests**: Created `tests/test_unwind_hardening.py` to verify system resilience against 503 errors and partial fills.

### Changed
- **Extended Client**: Refactored `place_market_order` to raise explicit `RuntimeError` on API failures, ensuring TUI retries are triggered.
- **Terminal UI**: Relabeled confusing "CRASH" logs to `EXT_DELAY (503)` and fixed a critical `AttributeError` in the 503 handler.

### Fixed
- **SDK Signature**: Corrected `ExtendedClient.get_trades` to use `market_names` instead of `market_name`.
- **Initialization**: Removed redundant URL patching in `ExtendedClient` initialization.

## [1.6.0] - 2026-01-21
### Added
- **GRVT Truth Fields**: Integrated `cumulative_fee` and `cumulative_realized_funding_payment` directly from the exchange.
- **Robust VPS Deployment**: Added `restart_vps_bot.sh` and updated `deploy.sh` for cleaner remote restarts.

### Changed
- **GRVT Connector**: Bypassed SDK filtering to capture hidden exchange fields.
- **Terminal UI**: Refactored "Fees/Fund" column to use cumulative exchange data and corrected signage (now treats negative API fees/funding as positive earnings/rebates).

### Removed
- **Obsolete Funding Loop**: Removed inaccurate background polling for GRVT funding payments.


## [1.5.2] - 2026-01-20
### Added
- **Edge Case Verification Suite (Phase 1 & 2)**: Created `tests/test_edge_cases.py` and `tests/test_edge_cases_v2.py` to simulate and verify system robustness against:
    - Asset mapping collisions.
    - Hedge failures (NAKED exposure).
    - Lite Funding API staleness.
    - Size precision quantization mismatches.
    - Order book liquidity voids.
    - SQLite database locking.
    - API rate-limit (429) cascade.
    - Minimum trade value violations.
- **Improved Test Mocking**: Standardized test environment for `GRVTClient` and `ShadowMonitor` simulations.

## [1.5.1] - 2026-01-19
### Fixed
- **Hedge Synchronization**: Resolved race condition where `filled_size` was updated before hedge confirmation, causing skipped fills on partial fill errors.
- **Production Crash (Funding)**: Fixed `TypeError` in trade analysis and optimizer when handling dictionary-based funding rates from Lite API.
- **TUI Stability**: Fixed `NoneType` formatting error in History Table for legacy NULL trades.
- **Unwind Logic**: Resolved `TradeLogger` context manager exception and added `finalize_unwind` database handler.
- **Shadow Audit**: Fixed attribute-access bug in `ShadowMonitor` for GRVT positions.
- **X10 Logging**: Resolved confusing "err" messages by correctly mapping `id` field for market orders.

### Added
- **Project Governance**: Created `.agent/DEBUG.md` and `.agent/TROUBLESHOOTING.md` for production continuity.
- **Phase 13**: Formalization and system audit completed.

## [1.5.0] - 2026-01-19

## [1.4.0] - 2026-01-13
### Added
- **Pro CLI Terminal**: `cli_terminal.py` - A high-performance, Textual-based TUI for real-time monitoring without browser overhead.
- **Live Mode Engine**: Zero-lag price streaming and delta tracking loop.
- **Taker Slippage Logic**: Explicit verification of hedge costs in the execution preview.

## [1.3.0] - 2026-01-12
### Added
- **Dynamic Trade Terminal**: Real-time asset metadata updates (Max Leverage, Mark Price, Liquidation Estimate) without page reloads.
- **Market Metadata Engine**: Automated fetching of leverage limits and mark prices from both DEXs.
- **Enhanced Trade Management**: Expanded trade logs with "per-trade" management and "Close" button capability.
- **Smart Strategy Preview**: Improved live yield calculations based on current exchange funding rates.

## [1.2.0] - 2026-01-12
### Added
- **Feature 13: Premium Dashboard**: Implemented Streamlit-based Command Center with real-time equity and delta tracking.
- **Feature 15: Rebalance Alerts**: Logic to detect >30% equity drift between DEXs.
- **Improved SDK Stability**: Added `nest_asyncio` and optimized event loop management for Streamlit.
- **Enhanced Connectors**: Standardized `get_funding_rate` and `get_balances` across both DEXs.

## [1.1.0] - 2026-01-12
### Added
- **Feature 9: Pair Discovery**: Automated mapping of overlapping markets (25+ pairs found).
- **Feature 10: Funding Arbitrage**: Scorer for net carrying costs.
- **Feature 11: OI Maximizer**: Randomized hold logic (48-96h) with seeded stability.
- **Feature 12: Tuesday Reset**: Automated weekly reminders for manual missions.
- **Feature 14: Telegram Alerts**: Functional bot integration for trade logs and warnings.

## [1.0.0] - 2026-01-12
### Added
- **Core Execution Engine**: Simultaneous Maker order on GRVT and Market hedge on Extended.
- **Feature 1 & 2: Multi-DEX Auth**: EIP-712 for GRVT and StarkKey for Extended.
- **Feature 8: Trade Logging**: SQLite persistence for all sub-trades.
- **Live Test Validation**: Successfully executed first DN ETH-USD pair on testnet.

## [0.1.0] - 2026-01-11
### Added
- Initial project structure.
- Base configuration with Pydantic.
- Mock connectors for GRVT and Extended.
- Implementation Plan (P0-P3).
