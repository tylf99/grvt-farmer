# Project Status
Last Updated: 2026-03-05 23:45

## Current State
The project is in a hardened production state. All critical execution bugs and responsiveness issues have been resolved.
- **Fixed /status Responsiveness**: Sequential blocking network calls in the Telegram bot have been eliminated.
- **Extended Client Caching**: `get_funding_rate` now uses cached market data, reducing latency from O(N) markets to O(1).
- **Parallel Monitoring**: `ShadowMonitor` now uses `asyncio.gather` to fetch GRVT and EXT data concurrently.
- **Fixed Stale Cache**: Simulated market orders on EXT use real-time mark prices (bypassing the cache).
- **Enforced Minimum Sizes**: Respects true exchange `min_order_size`, preventing rejection loops.

## What Is In Progress
Initial monitoring phase for the optimized status command and hardened logic.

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
