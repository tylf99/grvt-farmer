# Architecture: GRVT Funding Rate Fetcher

## Overview
This script is a standalone Node.js application designed to fetch real-time funding rates and mark prices for perpetual futures contracts on the GRVT exchange.

## Data Sources
- **Primary Data (Funding)**: `https://market-data.grvt.io/lite/v1/live_funding_rate_comparison`
  - This is an internal endpoint used by the GRVT UI. It provides accurate funding intervals (`fi`) and rates (`fr`) for all assets in a single batch.
- **Secondary Data (Price)**: `https://market-data.grvt.io/full/v1/ticker`
  - Used to fetch individual mark prices for the targeted instruments.

## Formula & Logic
The script calculates the annualized funding rate (APR) based on the funding interval:
- **Daily Rate** = `Interval_Rate * (24 / Interval_Hours)`
- **Annualized Rate** = `Daily_Rate * 365`

## Tech Stack
- **TypeScript**: Ensuring type safety and maintainable code.
- **Axios**: HTTP client for API requests.
- **p-limit**: Managing concurrency for multiple parallel mark price requests.
- **dotenv**: Environment variable management.
