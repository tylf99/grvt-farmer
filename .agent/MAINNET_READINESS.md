# Mainnet Readiness Checklist

This document tracks configuration hacks and "Testnet-only" logic that MUST be reverted or tuned before deploying to Mainnet with real capital.

## 1. Slippage & Price Logic
> [!CAUTION]
> Current slippage settings are extremely wide to handle Testnet illiquidity. Using these on Mainnet could result in **5% immediate loss** on every trade.

### GRVT Client (`dnaf/connectors/grvt_client.py`)
- [ ] **Revert `close_position` Slippage**:
    - *Current*: 2% (`1.02` / `0.98`) to bypass aggressive Testnet Price Bands.
    - *Mainnet*: Should be **0.1% - 0.5%** for liquid pairs like ETH/BTC.
    - *Action*: Change factors to `1.005` / `0.995`.
- [ ] **Review `Last Price` Fallback**:
    - *Current*: Falls back to `last_price` if Orderbook is empty (Bid/Ask = 0).
    - *Mainnet*: Orderbooks are never empty. Ensure logic prefers Bid/Ask execution for better pricing.

### Extended Client (`dnaf/connectors/extended_client.py`)
- [ ] **Revert `place_market_order` Slippage**:
    - *Current*: **5%** (`1.05` / `0.95`) to execute IOC orders across wide Testnet spreads.
    - *Mainnet*: **CRITICAL**. Reduce to **0.5% max** (`1.005` / `0.995`) to prevent front-running and bad execution.

## 2. Risk Management & Hardening
- [x] **V3 Risk Consolidator**: Orchestrated Shadow Monitor, Reconciler, and Margin Sentinel integrated.
- [ ] **Level 2 Autonomy (Auto-Hedge)**: Bot automatically closes unhedged legs after 120s of exposure.
- [ ] **Alert Thresholds**:
    - Review `MARGIN_ALERT_THRESHOLD` (currently 80%).
    - Review `DELTA_ALERT_THRESHOLD_USD` (currently $100).

## 3. Infrastructure & Setup
- [x] **Unified Environment Switching**: Support for `GRVT_ENV=mainnet` toggle in `.env` with auto-key mapping.
- [ ] **Telegram Alerts**: Ensure `TELEGRAM_CHAT_ID` is set to the Production Channel (if different).
- [ ] **Latency Auditing**: Active monitoring of ms delay between Maker fill and Taker hedge.

## 4. Bulletproof Monitoring & Self-Diagnosis
The following "Shadow" systems must be active to ensure I can maintain the bot without manual user verification:
- [x] **Shadow Monitor**: Autonomous loop verifying `GRVT Size + EXT Size ≈ 0` every 60s. (Integrated in Consolidator)
- [x] **DB Reconciler**: Automatic backfilling of trades from exchange history to SQLite. (Integrated in Consolidator)
- [ ] **Heartbeat Tracking**: Automatic detection of Websocket drops/API 429 errors.
- [ ] **Execution Audit**: Logged slippage gap analysis on every hedge.
- [ ] **Lockdown Mode**: Refuse boot if `ENV` vs `Keys` mismatch is detected.
