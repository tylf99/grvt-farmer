# ADR-0011: /close_force Flow & Manual Override Safety

Date: 2026-03-05
Status: ACCEPTED

## Context
Users reported that manually cancelling limit orders in the exchange UI caused the bot to immediately resubmit them, making it impossible to "manually" step in without a fight.

## Decision
The `/close_force` command is the designated safe "manual override".
**Flow**:
1. **Disable Sentinels**: Temporarily silences the `RiskConsolidator` to prevent it from fighting the manual action.
2. **Atomic Exit**: Uses the most aggressive GTT tier in `execute_market_order_smart` (Tier 4: 1.0% slippage) with `reduce_only=True` to clear the position.
3. **Reduced Reliance on UI**: Users should use `/close_force` instead of UI cancellations to ensure the bot's state machine stays in sync.

## Consequences
### Makes easier:
- Prevents the "bot vs human" race condition.
- Ensures clean, forced exits even in highly illiquid markets.

### Makes harder:
- Users must remember to use the bot command instead of the exchange UI for cancelling auto-hedges.
