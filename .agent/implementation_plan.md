# Phase 12: Unified Funding Rate Intelligence (Lite API)

## Goal Description
Achieve 100% funding rate accuracy by migrating from the volatile WebSocket `ticker` stream to the official GRVT "Lite" Comparison API. This provides batch updates for all instruments with explicit funding intervals and predicted rates.

## User Review Required
> [!NOTE]
> This approach simplifies the architecture by moving from "Push" (WebSocket) to a high-frequency "Poll" (REST) for funding data only. Real-time prices will still be available via the existing `GRVTStreamManager` if needed, but funding rates will be sourced from the more reliable Lite API.

## Proposed Changes

### [GRVT Connector](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_client.py)
#### [MODIFY] [grvt_client.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_client.py)
- **New Method**: `fetch_lite_funding_rates()`
  - Sends a POST request to `https://market-data.grvt.io/lite/v1/live_funding_rate_comparison`.
  - Updates a local `funding_cache` with normalized rates and explicit intervals (`fi`).
- **Update `get_funding_rate`**:
  - Prioritize data from the new `funding_cache`.

### [CLI Terminal](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/cli_terminal.py)
#### [MODIFY] [cli_terminal.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/cli_terminal.py)
- **Background Task**: Add `funding_polling_loop` that calls `client.fetch_lite_funding_rates()` every 10 seconds.
- **Initialization**: Start this loop in `startup_sequence`.

### [GRVT Stream Manager](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_stream.py)
#### [MODIFY] [grvt_stream.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_stream.py)
- **Cleanup**: Remove the flaky `v1.ticker.s` subscription and `_on_ticker_update` callback logic for funding, as it is no longer required.

## Verification Plan

### Automated Tests
- **[NEW] `tests/verify_lite_funding.py`**:
    - Script to call the Lite API endpoint directly.
    - Print a table of rates (BTC, ETH, SOL, BERA) and calculate annualized APY.
    - Assert that results align with the target ~10.95% for 8h intervals.

### Manual Verification
- Launch `cli_terminal.py`.
- Verify the `PositionsTable` shows the correct funding APY (e.g. ~10.95% for BTC).
- Confirm no `3030: Feed rate invalid` errors appear in the logs.
