# ADR-0010: EXT Execution Hardening

Date: 2026-03-05
Status: ACCEPTED

## Context
1. **Stale Prices**: The `ExtendedClient` cached market data for 60 seconds. During high volatility, this caused limit prices for simulated market orders to land far from the actual orderbook, leading to failed execution.
2. **Infinite Loops**: The `RiskConsolidator` only checked against the market's "step size" (lot size), but the exchange has a separate, larger "minimum order size". Small leftovers (e.g., 0.002 BNB) were below the min size, causing the exchange to reject orders while the bot continuously retried.
3. **Naked Trades**: `ExecutionManager` was attempting to hedge small delta fills that were valid on GRVT but invalid on EXT, leading to unhedged "naked" positions.

## Decision
1. **Real-time Pricing**: Modified `execute_market_order_smart` to fetch fresh market data directly from the SDK on every execution tier, bypassing the 60s cache.
2. **Minimum Size Enforcement**:
    - Added `get_instrument_min_size` to `ExtendedClient` to query the exchange's true `min_order_size`.
    - Patched `RiskConsolidator.auto_correct_desync` to skip any delta smaller than this true minimum.
    - Patched `ExecutionManager.execute_atomic_trade` to prevent trying to hedge remainders below the minimum size.

## Consequences
### Makes easier:
- Prevents infinite auto-hedge loops caused by exchange rejections.
- Increases fill reliability during volatile price action.
- Stops "naked trade" buildup from tiny remainders.

### Makes harder:
- Increases API calls to the Extended SDK slightly (one fresh fetch per market order attempt).

### Trade-offs accepted:
- Accepting a small network latency penalty (estimated ~100-200ms) for fresh prices in exchange for significantly higher execution reliability.
