# Research: Correct GRVT Funding and Fee Calculation

## Findings

My investigation into the GRVT API (v1) has revealed that the standard "Position" object contains hidden fields that are the definitive source for funding and fees. These fields are currently missing from the `grvt-pysdk` dataclass definitions, which explains why they were not easily visible during previous development.

### 1. Source of Truth
The `/full/v1/positions` endpoint returns the following key fields for each active position:

| Field | Description | Example Value |
| :--- | :--- | :--- |
| `cumulative_fee` | Total trading fees (taker/maker) paid since opening the position. | `-0.000194` |
| `cumulative_realized_funding_payment` | Total funding payments settled for this position. | `-0.055823` |
| `realized_pnl` | Trading PnL from partial closes (Purely price-based: `(exit - entry) * size`). | `0.0` |
| `unrealized_pnl` | Floating PnL of current open size (`(mark - entry) * size`). | `11.00` |

### 2. Analysis of the "Double Counting" Issue
The current implementation in `cli_terminal.py` manually aggregates the last 100 funding payments from history and adds them to `realized_base`. 

**The "Double Counting" likely happens because:**
- When a position is partially closed, the funding associated with the *closed* part might be getting mixed with the manual history aggregation if the logic isn't perfectly isolating "since open" versus "total history".
- However, since `realized_pnl` is `0.0` for open positions, the primary issue is likely **inconsistency** and **incompleteness** of the manual aggregation (limited to 100 entries).

### 3. Recommended Calculation
To accurately reflect the "Fees/Fund" column for a GRVT position:

- **Correct Fees/Fund Column**: Sum `abs(cumulative_fee)` + `abs(cumulative_realized_funding_payment)`.
- **Reasoning**: These fields are pre-aggregated by the backend per position, making manual history inspection obsolete.

## Proposed Strategy
1. **Update `GRVTClient`**: Modify `get_positions()` to preserve the raw JSON fields that the SDK's dataclasses currently filter out.
2. **Refactor `cli_terminal.py`**: 
   - Remove the `grvt_funding_agg` loop.
   - Use the `cumulative_*` fields directly for the "Fees/Fund" column.
3. **Verify Sign Consistency**: Confirm whether GRVT uses negative values for outflows (as seen in my debug) and ensure the UI displays them clearly as costs or offsets.
