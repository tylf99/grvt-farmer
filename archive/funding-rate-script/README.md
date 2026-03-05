# GRVT Funding Rate Fetcher

A robust Node.js script to fetch real-time funding rates from GRVT, calculate annualized rates based on dynamic intervals, and display results with mark prices.

## Features
- **Dynamic Asset Support**: Monitors BTC, ETH, BERA, SOL, PUMP, KPEPE, BLESS, and MON.
- **Accurate Intervals**: Automatically detects if an asset uses 4h or 8h funding (leveraging the GRVT `lite` API).
- **Mark Price Data**: Integrated fetching of current mark prices.
- **Annualization**: Calculates APY using `Rate * (24 / Interval) * 365`.
- **Outputs**:
  - Pretty-printed console table.
  - History log in structured JSON files.

## Documentation
Comprehensive project documentation is available in the `.agent/` folder:
- [Setup & Usage](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/.agent/funding-rate-script-setup.md)
- [Architecture & Methodology](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/.agent/funding-rate-script-architecture.md)
- [Changelog](file:///Users/tylerf/antigravity-projects-layer/grvt-farmer/.agent/CHANGELOG.md)

## Quick Start

1. **Install**
   ```bash
   npm install
   ```

2. **Run**
   ```bash
   npm start
   ```

## Methodology
The script treats the API value as the percentage rate for the interval:
- `Annualized % = API_Value * (24 / Interval_Hours) * 365`
- Example: `0.01` (8h) -> `0.01 * 3 * 365` = `10.95%`
