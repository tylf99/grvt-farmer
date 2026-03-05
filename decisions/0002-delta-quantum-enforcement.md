# ADR-0002: Delta Quantum Enforcement
Date: 2026-02-27
Status: ACCEPTED

## Context
A recurring trading loop was discovered in ZEC. 
- GRVT allows 0.01 ZEC lots.
- Extended (X10) requires 0.10 ZEC lots.
The bot would detect a 0.03 desync, round up to a 0.10 hedge on Extended, and then flip back because of the new over-hedge.

## Decision
Implement "Delta Quantum Enforcement" in the `RiskConsolidator`.
- The bot will only attempt to hedge if `abs(delta) >= exchange_min_lot_size`.
- If the delta is smaller than the minimum executable trade (sub-quantum), it is logged and ignored.

## Consequences
### Makes easier:
- **Stability**: Prevents infinite flip-flop loops on assets with low liquidity or large lot sizes.
- **Predictability**: The bot no longer "guesses" or rounds up small trades.

### Makes harder:
- **Residual Delta**: Small desyncs (e.g., 0.03 ZEC) will persist indefinitely, appearing in the "status" view.

### Trade-offs accepted:
- Accepting a small, unhedgable delta is safer than constant over-hedging loops which drain fees and generate unnecessary trades.
