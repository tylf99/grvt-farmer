# Specification: Unified Funding Rate Intelligence (Lite API Integration)

## 1. Goal
Ensure the `grvt-farmer` displays real-time funding rates with 100% accuracy, matching the GRVT official UI. This includes accurate predicted rates, funding intervals (4h vs 8h), and annualized APY/APR calculations.

## 2. Research Findings
Another agent successfully implemented a high-performance fetcher using an internal "lite" endpoint. This approach is superior to WebSocket ticker streams for funding data because:
- **Batch Retrieval**: Returns data for all instruments in a single JSON block.
- **Accurate Intervals**: Explicitly provides the funding interval (`fi`) in hours.
- **Official Source**: Uses the same data source as the `grvt.io` comparison UI.
- **Simplicity**: Avoids complex WebSocket `selectors`, `rate` limits (e.g., `@1000`), and intermittent "malformed syntax" errors.

## 3. Technical Reference
- **Endpoint**: `https://market-data.grvt.io/lite/v1/live_funding_rate_comparison`
- **Method**: `POST`
- **Payload**: `{}` (Empty JSON object)
- **Response Structure**:
```json
{
  "e": [
    {
      "i": "BTC_USDT_Perp",
      "fi": 8,
      "fr": [
        { "e": "grvt", "fr": 0.0100 },
        { "e": "binance", "fr": 0.0120 }
      ]
    }
  ]
}
```

## 4. Proposed Changes

### 4.1. [grvt_client.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_client.py)
- **New Method**: `fetch_lite_funding_rates(self)`
  - Performs a `POST` request to the lite endpoint.
  - Parses the response and updates a local cache.
  - Normalizes the `fr` value (it appears to be a percentage, e.g., `0.01` for `0.01%`).

### 4.2. [grvt_stream.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/dnaf/connectors/grvt_stream.py)
- **Refactor**: Remove or disable the Ticker-based funding rate logic.
- **Retention**: Keep the WebSocket architecture for real-time *price* updates if needed, but detach funding rate logic from it to improve stability.

### 4.3. [cli_terminal.py](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/cli_terminal.py)
- **Background Task**: Add a dedicated periodic task (every 10-30s) to call `fetch_lite_funding_rates`.
- **Display**: Use the cached rates for APY calculations in the `PositionsTable`.

## 5. Annualization Formula
To match the UI screenshots (e.g., `~10.95%`):
- **Daily Rate** = `Raw_Rate * (24 / Interval_Hours)`
- **Annualized Rate** = `Daily_Rate * 365`

*Example: BTC at 0.01% with 8h interval:*
`0.01 * (24 / 8) * 365 = 10.95%`

## 6. Verification Plan
- [ ] Run standalone test script to fetch and log BERA and BTC rates.
- [ ] Cross-reference results with the live [GRVT Funding UI](https://grvt.io/exchange/funding-comparison).
- [ ] Verify that the CLI monitor updates dynamically without hitting rate limits.
