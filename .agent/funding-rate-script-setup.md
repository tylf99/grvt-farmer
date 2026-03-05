# Setup Guide: Funding Rate Script

## Prerequisites
- Node.js (v18+)
- npm

## Installation
1. Navigate to the script directory:
   ```bash
   cd funding-rate-script
   ```
2. Install dependencies:
   ```bash
   npm install
   ```

## Configuration
Create a `.env` file in the `funding-rate-script` directory with:
```env
# Optional: environment name for JSON metadata
ENV=mainnet
```

## Running the Script
To fetch once:
```bash
npm start
```

## Output
- **Console**: Displays a sorted table of current rates and mark prices.
- **File**: Saves a JSON file named `funding_rates_${timestamp}.json` with full metadata and processed values.
