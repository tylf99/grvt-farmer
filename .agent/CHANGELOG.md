# Changelog - Funding Rate Script

## [1.8.0] - 2026-01-29

### Added
- **Maker-Style Unwind**: Added optional `maker_only` support to `GRVTClient` and a toggle in the TUI to capture rebates/points during trade closure.
- **Pessimistic Verification**: Implemented strict post-unwind position verification across both DEXs to prevent false "COMPLETE" status reporting.
- **Fail-Safe Alerting**: Added `VERIFY_FAILED` status and Telegram alerts for cases where API glitches prevent certain verification.

### Fixed
- **Silent API Failures**: Hardened `ExtendedClient` to raise explicit `RuntimeError` exceptions on API read errors (503, 401, etc.), triggering TUI retries.
- **Misleading Success Logs**: Fixed a bug where empty position lists (due to API delay) were incorrectly interpreted as successful closures.

## [1.0.0] - 2026-01-19

### Added
- Initial implementation of GRVT Funding Rate Fetcher.
- Support for BTC, ETH, BERA, SOL, PUMP, KPEPE, BLESS, and MON.
- Batched funding rate fetching via GRVT 'lite' API.
- Parallel mark price fetching with retry logic.
- JSON and Console table output.
- Dynamic annualization calculation based on asset-specific intervals.
- Corrected annualization formula: `Annualized % = Rate% * (24/fi) * 365`.
