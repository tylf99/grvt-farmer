# Complete Guide to API Data Extraction & Accuracy (GRVT & Extended)

> **FOR FUTURE AI AGENTS**: Read this document thoroughly before writing any scripts that pull trading data, calculate PnL, or compute trading volume for the DNAF farming bot. This document contains hard-learned ground truths about these specific APIs that are completely counter-intuitive but absolutely required for financial accuracy.

## 1. GRVT API Ground Truths

The GRVT API has several specific behaviors related to sign conventions, pagination, and external yields that must be handled precisely.

### A. Sign Conventions (CRITICAL)
In the GRVT API, negative numbers for fees and funding actually mean you are *receiving* money, while positive numbers mean you are *paying* money.

| Metric | API Value | Meaning for Account | 
| :--- | :--- | :--- |
| **Funding Payment** | Negative (`-x.xx`) | **Profit** (You are being paid by the other side) |
| **Funding Payment** | Positive (`+x.xx`) | **Cost** (You are paying the other side) |
| **Trading Fee** | Negative (`-x.xx`) | **Profit** (Maker rebate received) |
| **Trading Fee** | Positive (`+x.xx`) | **Cost** (Taker fee paid) |
| **Realized PnL** | Negative/Positive | Standard interpretation (Positive = Profit, Negative = Loss) |

**Correct Formula for True Net PnL on GRVT:**
```python
# Because negative funding/fees are profit, subtracting them ADDS to the net PnL correctly.
net_pnl = realized_pnl - funding - fees
```

### B. Pagination Blindness (`end_time` logic)
Standard pagination using `start_time` parameter on the `/full/v1/fill_history` or `/full/v1/funding_payment_history` endpoints **will silently drop historical data** once you exceed a certain number of recent rows. To get a comprehensive history:
1. Always traverse the history backwards.
2. Start from `current_timestamp` as your `end_time`.
3. Fetch a batch, find the timestamp of the oldest record in that batch, subtract 1 millisecond, and use that as the new `end_time` for the next request.
4. Stop when the records returned are older than your desired `start_time`.

### C. Yield vs. Trade PnL (Earn on Equity)
GRVT pays passive yield on unused equity. This is transferred straight to the account balance and **does not appear in the fill or funding history**.
* It appears in the transfer history as `TRADING_DEPOSIT_YIELD_INCENTIVE`.
* **Impact**: If you sum all fills and funding, your calculated "Trading Net PnL" will always be slightly lower than the actual Account Equity delta because of this passive yield.

## 2. Extended (X10) API Ground Truths

The Extended (X10) exchange operates with completely different paradigms for reporting historical results.

### A. PnL Pre-Aggregation
* **CRITICAL**: The `realised_pnl` field returned by the Extended API on closed positions **ALREADY INCLUDES** both the funding paid/received and the trading fees. 
* Do **NOT** attempt to subtract or add funding fees again, or you will double-count them.
* PnL logic for Extended is simply: `net_pnl = position.realised_pnl`

### B. Volume Calculation
Extended API closed position endpoints do not report "volume" directly as part of the summary. To match the UI volume metrics cleanly:
```python
# Volume = (Size * Entry Price) + (Size * Exit Price)
volume = (size * open_price) + (size * exit_price)
```

## 3. Weekly Boundaries & Point Distributions

The point farming programs for both exchanges run on distinct weekly schedules in UTC. Aggregating volume or PnL incorrectly will result in mismatched point attribution.

* **GRVT Point Week**: `Wednesday 00:00:00 UTC` to `Tuesday 23:59:59 UTC`
* **Extended Point Week**: `Tuesday 00:00:00 UTC` to `Monday 23:59:59 UTC`

When generating reports (`PERFORMANCE.md`), ensure that data is cleanly partitioned using these explicit timezone-aware windows for the respective platforms.

## 4. Reference Code for Data Accuracy

If you must audit or pull records, use the proven logic established in these scripts:
- `tools/definitive_pnl_audit.py` (For correct sign-math aggregation)
- `dnaf/reports/pnl_report.py` (For correct active pagination strategies)
- The "Golden Record" of truth for all historical trading behavior up to mid-Feb 2026 is located in `forensic_audit_master_v3.csv`.
