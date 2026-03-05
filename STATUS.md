# Project Status
Last Updated: 2026-03-05 11:15

## Current State
The project is in a hardened production state. All critical execution bugs related to the Extended (EXT) exchange have been resolved and verified via a formal **Mixture of Experts (MoE) Audit**.
- **Fixed Stale Cache**: Simulated market orders on EXT now use real-time mark prices to calculate limit order bounds, bypassing the previous 60s TTL.
- **Enforced Minimum Sizes**: Both the `RiskConsolidator` (auto-hedge) and `ExecutionManager` (atomic trades) now respect the true exchange `min_order_size` (e.g., 0.01 BNB), preventing continuous rejection loops for sub-minimum remainders.
- **Verification**: Verified via a local unit test suite (`tests/test_ext_hardening_verification.py`, 3/3 passing) and live VPS log observation for sub-minimum BNB deltas.
- **Manual Overrides**: The `/close_force` command is fully operational and safe to use, disabling the risk sentinel to allow manual exiting without bot interference.

## What Is In Progress
Initial monitoring phase for the hardened logic during high-volatility events.

## Architecture
- [Managed Services]: Bot runs as `dnaf-bot.service` on the VPS (143.198.205.131).
- [Shadow Auditor]: Performs independent delta and PnL audits directly against exchange APIs.
- [Execution Hardening]: Real-time SDK polling inside execution loops to ensure limit order proximity to the book.
- [Emergency Exit]: Aggressive 3% slippage GTT with sentinel silencing for manual overrides.

## What Has Been Tried and Abandoned
| Approach | Reason Abandoned | Date |
|----------|-----------------|------|
| Manual Tmux | Prone to SIGHUP kills on SSH disconnect. | 2026-02-27 |
| Rounding to Min Lot | Caused over-hedging and infinite loops. | 2026-02-27 |
| Hybrid Fast-Track | Fundamentally incompatible with illiquid coins. | 2026-03-02 |
| step_size checking | Insufficient; exchange uses separate min_order_size. | 2026-03-05 |

## Active Constraints
- No active hedging logic allowed in `manual_hedge_watchdog.py`.
- 1.0% maximum slippage on manual `FORCE CLOSE` (standard tiering).
- Use `/close_force` instead of UI cancellation to prevent bot resubmission.

## Known Issues
- ZEC desync of ~0.03 exists due to exchange lot-size limits (0.10 min).

## Environment Notes
- **VPS**: 143.198.205.131
- **Logs**: `journalctl -u dnaf-bot -f`
- **Audit Tool**: `PYTHONPATH=. ./venv/bin/python3 tools/deep_vps_audit.py`
- **Audit Artifact**: `audit_moe_hardening.md` (Formal MoE review)
