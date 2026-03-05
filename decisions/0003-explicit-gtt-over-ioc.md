---
# ADR-0003: Explicit GTT with Polling over IOC for Fast-Track Execution
Date: 2026-03-02
Status: ACCEPTED

## Context
The "Hybrid Fast-Track" execution sequence was introduced to minimize latency during extreme volatility by executing Immediate-Or-Cancel (IOC) orders with dynamic slippage. If the IOC failed to fully fill, it fell back to a patient Good-Till-Time (GTT) order.

However, a race condition was discovered where the Extended exchange API’s indexer emits an interim `HTTP 404` and a subsequent "false CANCELLED" status with `0.0` fills before syncing the actual `FILLED` data from the matching engine. The bot's polling loop, treating `CANCELLED` as a terminal state, prematurely triggered the fallback sequence using the full original order size—thereby duplicating the hedge.

Polling the indexer for an IOC terminal state was proven deterministically unsafe due to the `404 -> CANCELLED -> FILLED` transition lag.

## Decision
Abandon the `TimeInForce.IOC` approach for Fast-Track executions.

Instead, the Fast-Track sequence now uses a dynamic 60-second `TimeInForce.GTT` order, paired with an explicit 5-second timeout and a direct `cancel_order` API call. 

If the 5-second polling loop times out, the bot attempts to cancel the order. To defend against network timeouts during cancellation (Red Team verification), the bot tracks cancellation success and hard-aborts the fallback sequence if the explicit cancel request fails to reach the exchange.

## Consequences
### Makes easier:
- State Machine deterministic tracking (GTT orders mathematically remain `OPEN` until fully filled or explicitly cancelled, bypassing ghost cancel bugs).
- Accurate tracking of complex partial fills during high volatility.

### Makes harder:
- Code complexity; requires an explicit cancellation block and careful handling of network timeouts during the cancel request to prevent hanging orders.

### Trade-offs accepted:
- We trade the theoretical "cleanliness" of an auto-cancelling IOC for the state-machine guarantee of a self-managed GTT, accepting a slightly more complex execution pipeline for bulletproof reliability against duplicate fills.
---
