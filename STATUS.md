# Project Status
Last Updated: 2026-03-15 08:30

## Current State
The bot is production-usable on the DigitalOcean VPS, but it is not considered fully bulletproof.
- **Production Host Confirmed**: Live bot runs as `dnaf-bot.service` on `143.198.205.131` from `/root/grvt-farmer`.
- **GRVT Stream Dispatch Fixed**: Removed repeated `No callback found for stream=v1.ticker.s` log spam by correctly routing ticker messages through the ticker callback path.
- **Graceful Shutdown Fixed**: Service now stops risk loops before connector teardown and explicitly closes GRVT SDK sessions, eliminating `Unclosed client session` and `RuntimeError: no running event loop` errors during restart.
- **Startup / Runtime Supervision Added**: Critical service tasks are now supervised. If the funding poller, Telegram bot, risk manager, or heartbeat task dies unexpectedly, the service fails fast so `systemd` can restart it.
- **Targeted Regression Tests Added**: Focused tests now cover GRVT stream dispatch, GRVT client shutdown cleanup, and service supervision behavior.

## What Is In Progress
Short live-monitoring phase for the new service supervision and shutdown hardening.

## Architecture
- [Managed Services]: Bot runs as `dnaf-bot.service` on the VPS (143.198.205.131).
- [Shadow Auditor]: Performs independent delta and PnL audits directly against exchange APIs.
- [Execution Hardening]: Real-time SDK polling inside execution loops to ensure limit order proximity to the book.
- [Emergency Exit]: Aggressive 3% slippage GTT with sentinel silencing for manual overrides.
- [Service Supervision]: `bot_service.py` supervises critical long-lived tasks and escalates unexpected task death to process failure.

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
- Existing broader test suite is not fully clean:
  - `tests/test_monitor_logic.py` is broken due to missing fixtures.
  - `tests/unit/test_execution_safety.py::test_zec_loop_break_logic` is stale and still targets removed execution paths.
- Telegram polling still subscribes with `allowed_updates="[]"`, so unsupported Telegram update shapes are still a reliability risk until explicitly filtered or constrained.
- Duplicate-fill and slow-hedge risks are reduced but not proven eliminated under all live volatility conditions.

## Environment Notes
- **VPS**: 143.198.205.131
- **Logs**: `journalctl -u dnaf-bot.service -f`
- **Audit Tool**: `PYTHONPATH=. ./venv/bin/python3 tools/deep_vps_audit.py`
- **Audit Artifact**: `audit_moe_hardening.md` (Formal MoE review)
- **Git**: Production hardening committed to `origin/main` at `0be7eda`
