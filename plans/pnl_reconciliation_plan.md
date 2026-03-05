# PnL Reconciliation Plan

## Problem Summary

The `PERFORMANCE.md` report shows **+$22.99 profit**, but the "Absolute Truth" based on deposits (~$2,524) vs current equity (~$2,270) indicates an actual loss of **~$250-$300**.

## Root Cause Analysis

### The Sign Convention Bug

The script [`tools/report_from_csv_final.py`](tools/report_from_csv_final.py:78) has incorrect sign handling for GRVT funding:

```python
# CURRENT (WRONG):
pnl = s["pnl"] + s["fund"] - s["fees"]
```

### Correct GRVT Sign Conventions

Per SESSION_SUMMARY.md:

| Component | API Value | Meaning | Calculation |
|-----------|-----------|---------|-------------|
| **Funding** | Negative (-10.0) | Profit (being paid) | `Net_PnL += (-Funding)` |
| **Funding** | Positive (+5.0) | Cost (paying) | `Net_PnL += (-Funding)` |
| **Fees** | Negative (-0.05) | Profit (maker rebate) | `Net_PnL += (-Fee)` |
| **Fees** | Positive (+0.10) | Cost (taker fee) | `Net_PnL += (-Fee)` |

### The Fix

```python
# CORRECT:
pnl = s["pnl"] - s["fund"] - s["fees"]
```

**Verification:**
- Funding = -10.0 (profit): `- (-10.0)` = +10.0 → ADDS profit ✓
- Funding = +5.0 (cost): `- (+5.0)` = -5.0 → SUBTRACTS cost ✓
- Fee = -0.05 (rebate): `- (-0.05)` = +0.05 → ADDS profit ✓
- Fee = +0.10 (cost): `- (+0.10)` = -0.10 → SUBTRACTS cost ✓

## Data Verification

### Feb 06 LINEA Hedge (from CSV)

| Platform | Timestamp | Type | Realized PnL |
|----------|-----------|------|--------------|
| EXT | 2026-02-06 13:12:05 | POSITION_CLOSE | **-$248.99** |
| GRVT | 2026-02-06 13:25:15 | FILL | **+$4.36** |
| GRVT | 2026-02-06 13:25:30 | FILL | **+$245.69** |

**Net Hedge Result:** $250.05 - $248.99 = **+$1.06** (tiny profit, correctly balanced)

The hedge data in the CSV is correct. The issue is purely in the aggregation script.

## Implementation Steps

### Step 1: Fix the Sign Logic

Modify [`tools/report_from_csv_final.py`](tools/report_from_csv_final.py:78):

```python
# Change line 78 from:
pnl = s["pnl"] + s["fund"] - s["fees"]

# To:
pnl = s["pnl"] - s["fund"] - s["fees"]
```

### Step 2: Re-run the Report

Execute the corrected script to regenerate `PERFORMANCE.md`.

### Step 3: Validate Against Absolute Truth

Expected total PnL should be approximately **-$250 to -$300** (matching the deposit vs equity delta).

## Expected Outcome

After the fix:
- **GRVT Total PnL**: Should decrease significantly (funding costs were being added instead of subtracted)
- **Extended Total PnL**: No change (already correct - uses realised_pnl directly)
- **Grand Total PnL**: Should show approximately **-$250 to -$300**

## Files to Modify

1. [`tools/report_from_csv_final.py`](tools/report_from_csv_final.py) - Fix sign logic on line 78
2. [`PERFORMANCE.md`](PERFORMANCE.md) - Regenerate with corrected data

## Diagram: Sign Convention Flow

```mermaid
flowchart TD
    subgraph GRVT_API [GRVT API Returns]
        F1[Funding: -10.0]
        F2[Funding: +5.0]
        E1[Fee: -0.05]
        E2[Fee: +0.10]
    end

    subgraph Meaning [Actual Meaning]
        M1[Negative Funding = PROFIT]
        M2[Positive Funding = COST]
        M3[Negative Fee = REBATE]
        M4[Positive Fee = COST]
    end

    subgraph Calculation [Correct Calculation]
        C1[Net_PnL += -Funding]
        C2[Net_PnL += -Fee]
    end

    F1 --> M1 --> C1
    F2 --> M2 --> C1
    E1 --> M3 --> C2
    E2 --> M4 --> C2
```
