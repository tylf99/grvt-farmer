# Funding Rate Divergence: Algotrader Strategy 🧢

When trading delta-neutral across two different DEXs, **Funding Rate Divergence** is your biggest operational risk. This happens when the cost to hold a Long on GRVT is significantly higher than the payment you receive (or cost you pay) for the Short on Extended.

## 1. The "Negative Carry" Trap
If `GRVT_Funding > Extended_Funding`, you are "bleeding" capital every 8 hours. 

**The Algotrader Rule:** Never hold a position where the historical daily bleed exceeds **1/10th** of the expected airdrop ROI, unless there is a strategic 이유 (e.g. hitting a specific volume tier).

## 2. Mitigation Strategies

### A. The "Exit & Rotate" (Dynamic Reallocation)
Don't be "wedded" to a pair. 
-   **Logic**: If Net Funding > 0.05%/day, flag the pair for exit.
-   **Action**: Close the current ETH pair and open a "Discovery" scan. If SOL has a negative net cost (meaning you get *paid* to farm), rotate the capital there.
-   **Implementation**: This is why we built `get_best_farming_pairs`. The bot should check this every 8 hours.

### B. The "Point-Adjusted Yield" (PAY) Calculation
Calculate your **True Yield**:
`True_Yield = (Airdrop_Points_Value) + (DEX_Rebates) - (Funding_Bleed) - (Trading_Fees)`
-   If `True_Yield` is negative, your "free" airdrop is actually costing you more than if you just bought the token later. 
-   **Suggestion**: We should implement a "Threshold Alert" in Telegram that triggers if the PAY goes negative based on an estimated point-to-dollar conversion.

### C. Basis Arbitrage (Futures vs Perps)
If GRVT Perpetual funding is too high, check if GRVT has **Dated Futures**.
-   **Logic**: Futures have no funding rates; they trade at a Premium or Discount to spot.
-   **Action**: If the Perp-Future basis is lower than the expected funding cost over 2 days, use the Future as the leg instead.

### D. Liquidity Provision (LP) Hedging
Instead of a simple Short on Extended, provide liquidity in a **Uni V3 stable-pair** or **GMX-style vault** that has a partial correlation to your delta.
-   *Advanced only*: This adds impermanent loss risk but can offset funding costs with trading fees.

## 3. Immediate Recommendation
For DNAF, I suggest we stick to **A & B**:
1.  **Monitor Net Cost**: Use the `is_safe` flag we built in the Optimizer.
2.  **Auto-Closure**: Add a "Stop-Loss" for funding. If the net cost exceeds a certain amount over 24h, the bot should automatically unwind the pair and alert you to pick a new one.

**Which of these strategies would you like me to automate first?**
