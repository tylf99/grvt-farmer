# ADR-0012: Service-Level Task Supervision and Graceful Shutdown

Date: 2026-03-15
Status: ACCEPTED

## Context
1. The production bot ran under `systemd`, but `bot_service.py` launched critical background loops with bare `asyncio.create_task(...)` and never supervised them.
2. If the funding poller, Telegram bot, risk loops, or heartbeat task died unexpectedly, the Python process could remain alive and appear healthy to `systemd` while core functionality was already broken.
3. Shutdown previously relied on best-effort event-loop teardown. GRVT SDK sessions and websocket components could survive into interpreter shutdown, causing `Unclosed client session` and `RuntimeError: no running event loop` noise and increasing restart fragility.

## Decision
1. Treat critical service loops as supervised tasks owned by `DNAFService`.
   - Track task handles.
   - Attach completion callbacks.
   - Escalate unexpected task exit to a fatal service error so the process stops and `systemd` can restart it.
2. Keep long-lived components attached to their real loops.
   - `TelegramBot.start()` now stays attached to `poll_loop()`.
   - `RiskConsolidator.run_loops()` now stays attached to the monitoring loop set.
3. Add retry-wrapped startup for critical boot-time external dependencies.
   - Initial GRVT funding fetch.
   - GRVT stream startup.
4. Make shutdown ordered and explicit.
   - Stop risk loops first.
   - Stop stream manager before closing GRVT clients.
   - Explicitly close SDK-owned sessions and clear references.

## Consequences
### Makes easier:
- Prevents false-positive "healthy" service state when a critical async task dies.
- Improves `systemd` recovery semantics by failing fast on real runtime failures.
- Produces cleaner restart behavior with fewer leaked-session errors.

### Makes harder:
- The service becomes intentionally less tolerant of silent partial failure; a dead critical loop now causes full process restart.
- Startup may take slightly longer during transient upstream issues because critical boot steps are retried before failure.

### Trade-offs accepted:
- Favoring explicit process restart over partial degraded operation is acceptable because this is a trading bot where silent loss of monitoring or operator control is more dangerous than a quick supervised restart.
