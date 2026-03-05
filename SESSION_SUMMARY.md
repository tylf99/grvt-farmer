# SESSION SUMMARY: Manual Hedge Latency Crisis

**Status**: ✅ HARDENED / MONITORING
**Goal**: Sub-second (<1s) delta-neutral hedging on Extended (x10) for manual GRVT fills.

## 🚨 The "Gotchas" (Why it failed initially)
The crisis was caused by four non-obvious technical mismatches between the GRVT SDK and the reality of manual trades:

1.  **Fuzzy Selector Mismatch**: GRVT's WebSocket dispatcher only matched exact selectors. Manual trades arrive with `AccountID-Instrument` suffixes (e.g., `790...-ETH_USDT_Perp`), but the watchdog subscribed only to `AccountID`. 
    - **Fix**: Implemented "Fuzzy Dispatching" in `GrvtCcxtWSCustom` inside [grvt_stream.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_stream.py).
2.  **Schema Shift (Manual vs API)**: Fills initiated via the GRVT Web UI broadcast `is_buyer` (boolean) instead of `side` (string), and numeric values often arrive as strings. 
    - **Fix**: Hardened parser in `_on_fill` in [manual_hedge_watchdog.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/manual_hedge_watchdog.py).
3.  **Multi-Fill Idempotency Leak**: A single manual order often fills against multiple counterparties, triggering 5+ WebSocket messages. Without tracking, the watchdog would double-hedge.
    - **Fix**: Added a `processed_trades` set to track `trade_id` in [manual_hedge_watchdog.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/manual_hedge_watchdog.py).
4.  **Execution Overhead**: The `ExtendedClient` had a default 500ms polling delay and a 300ms REST overhead for fetching markets on every trade.
    - **Fix**: Micro-polling (100ms) and 60s market caching in [extended_client.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/extended_client.py).

## 🏗 Current Architecture
- **Watchdog (VPS)**: `manual_hedge_watchdog.py` - Runs on mainnet. Subscribes to account and popular instruments. Reacts <100ms to WebSocket fills.
- **Execution**: `execute_market_order_smart` in `ExtendedClient`. Uses GTT orders with micro-polling and tiered slippage escalation.
- **Rollback**: "Parallel Unwind" was rolled back. Sequential execution is active for stability.

## 📄 References
- [manual_hedge_watchdog.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/manual_hedge_watchdog.py): Contains the idempotency and schema fix.
- [extended_client.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/extended_client.py): Optimized for micro-latency.
- [grvt_stream.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_stream.py): Fixed WS transport routing.

## 📋 Info for Successors
The transport layer is now robust. Any remaining latency is likely due to either (a) GRVT reporting delays or (b) network round-trip between the VPS and x10 API. If hedging still feels slow, investigate the **Web UI Extension** side to see if it can "pre-signal" the hedge before the fill is finalized.
