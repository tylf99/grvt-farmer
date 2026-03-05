# DNAF: Delta-Neutral Airdrop Farmer 🤖

DNAF is a high-performance, automated trading bot designed to farm airdrop points (specifically for **GRVT**) while minimizing market risk. It achieves this by executing **Delta-Neutral (DN)** trades: acting as a "Maker" on GRVT to maximize rebates/points and immediately hedging the exposure with a "Market" order on **Extended (x10)**.

## 🏗 Architecture

The project follows a modular, extensible architecture designed for stability and low-latency execution.

### Core Modules (`dnaf/`)
-   **`auth/`**: Handles secure authentication. Uses EIP-712 signing for GRVT sessions and Starknet-based key management for Extended.
-   **`connectors/`**: Wrapper clients for DEX SDKs. 
    -   `GRVTClient`: Integrates `grvt-pysdk`. Directly utilizes exchange truth fields (`cumulative_fee`, `cumulative_realized_funding_payment`) by bypassing SDK dataclass parsing for 100% accurate cost tracking. Features a high-performance **Lite API Integration** for funding rates.
    -   `GRVTStreamManager`: (New in Phase 11) Manages persistent WebSocket connections to GRVT `ticker.s` streams for sub-second monitoring.
    -   `ExtendedClient`: Integrates `x10-python-trading-starknet` for Starknet-based settlement and hedging.
-   **`strategy/`**: The brain of the bot.
    -   `DeltaNeutralStrategy`: Orchestrates the "Maker-Taker" pair trade. Ensures the hedge is fired only after the maker fill is confirmed.
    -   `MarketOptimizer`: Handles "Pair Discovery" (matching ETH/BTC/SOL across DEXs), "Funding Arbitrage" (cost analysis), and "OI Maximizer" (randomized hold logic).
-   **`storage/`**: Persistence layer using **SQLite** (`aiosqlite`) for tracking trade history, prices, and net delta.
-   **`alerts/`**: Notification engine for **Telegram**. Sends fills, rebalance warnings, and weekly reset reminders.

### 📊 Monitoring
-   **Pro Terminal (`cli_terminal.py`)**: A high-performance TUI with real-time WebSocket-backed funding and PnL updates.
-   **Opportunity Monitor**: Scans both DEXs and uses the `GRVTStreamManager` cache for near-instantaneous arbitrage scoring.
-   **Streamlit Dashboard**: A real-time Command Center with a dedicated **Live Mode** for 1-second price/PnL updates.

---

## 🚀 Execution Logic

1.  **Discovery**: `MarketOptimizer` scans both DEXs for overlapping instruments.
2.  **Scoring**: It calculates the **Net Carrying Cost** (GRVT Funding Rate - Extended Funding Rate).
3.  **Execution**: 
    -   Place a **Limit Order** on GRVT slightly above/below the mid-price (Maker).
    -   Wait for a fill (polling status via SDK).
    -   On fill: Immediately fire a **Market Order** on Extended for the exact same size.
4.  **Monitoring**: The bot logs the trade and begins the "OI Maximization" phase, holding for a randomized 48–96 hours.
5.  **Alerting**: If equity drifts between platforms (due to PnL or funding), the bot alerts via Telegram to rebalance.

---

## 🛠 Setup & Usage

1.  **Install Dependencies**:
    ```bash
    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt
    ```
2.  **Configure Environment**:
    Fill in your API keys in `.env` (use `.env.example` as a template).
3.  **Run Dashboard**:
    ```bash
    streamlit run dashboard.py
    ```
4.  **Run Live Test**:
    ```bash
    python3 tests/live_dn_trade.py
    ```
5.  **Run Pro Terminal**:
    ```bash
    python3 cli_terminal.py
    ```
6.  **Run Robustness Tests**:
    ```bash
    ./venv/bin/python3 -m unittest tests/test_edge_cases.py
    ./venv/bin/python3 -m unittest tests/test_edge_cases_v2.py
    ```

---

## 🛡 Testing & Robustness

A dedicated verification suite ensures the system handles critical failure points:
- **Test Suite 1 (`tests/test_edge_cases.py`)**: Covers asset mapping, hedge failures, and API staleness.
- **Test Suite 2 (**`tests/test_edge_cases_v2.py`**)**: Covers precision mismatches, liquidity voids, DB locking, rate limits, and min-trade violations.
- **Test Suite 3 (**`tests/test_unwind_hardening.py`**)**: Verifies the 3-layer safety net for unwinds, including 503 retry loops and post-trade verification.

---

## 📜 Legal & Risk Disclosure
This software is for educational and testing purposes. Cryptocurrency trading involves significant risk. Always test on **Testnet** before deploying to Mainnet. The developers are not responsible for any financial losses.
