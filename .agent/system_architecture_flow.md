# DNAF: System Architecture & Operational Flow

This document provides a highly detailed ASCII-mapped flow of the **Delta-Neutral Airdrop Farmer (DNAF)**. It illustrates how the system initializes, executes trades, manages risk, and handles automated maintenance.

---

## 🏗 High-Level System Architecture

```ascii
                                    +-----------------------+
                                    |    USER INTERFACE     |
                                    |  (Streamlit Dash)     |
                                    +----------+------------+
                                               |
                                               v
        +--------------------------------------+--------------------------------------+
        |                                                                             |
        v                                      v                                      v
+-------+---------------+        +-------------+-------------+        +---------------+-------+
|    DEX CONNECTORS     |        |      STRATEGY ENGINE       |        |    ALERTS & DATABASE  |
| (grvt_client, ext_...) | <----> | (delta_neutral, optimizer) | <----> | (telegram, sqlite)   |
+-------+---------------+        +-------------+-------------+        +---------------+-------+
        |                                      ^                                      |
        |              +-----------------------+-----------------------+              |
        |              |                                               |              |
        v              v                                               v              v
+-------+--------------+-------+                               +-------+--------------+-------+
|         EXTERNAL APIs        |                               |       STAGING/STORAGE        |
|  (GRVT Edge, x10 Gateway)    |                               |  (db.sqlite, .env config)    |
+------------------------------+                               +------------------------------+
```

---

## 🔄 Detailed Operational Lifecycle

### 1. Initialization & Discovery
When the bot starts, it first secures authentication and identifies where the opportunities are.

```ascii
[ START ]
    |
    v
+---v-------------------+
|  AUTHENTICATION       |
|  - Load .env keys     |
|  - EIP-712 (GRVT)     | ----> [ Fails? ] ----> [ Log Error / Notify Telegram ]
|  - StarkKey (x10)     |
+---+-------------------+
    |
    v
+---v-------------------+       Feature 9: Pair Discovery
|  MARKET OPTIMIZER     | <--- Standardizes symbol names
|  - Fetch GRVT Mkt List|      (e.g., ETH_USDT_Perp -> ETH-USD)
|  - Fetch x10 Mkt List |
+---+-------------------+
    |
    v
+---v-------------------+       Feature 10: Funding Arbitrage
|  SCORING ENGINE       | <--- Formula: Net = (GRVT_FR - EXT_FR)
|  - Fetch Rates        |
|  - Rank by Carry Cost | ----> [ Cost > 0.05%/day? ] ----> [ Mark "Unsafe" ]
+---+-------------------+
    |
    v
[ SELECTION: BEST PAIR ]
```

---

## 2. Execution Flow (Delta-Neutral Pair)
This is the "Atomic Maker-Taker" sequence used to capture rebates while remaining hedged.

```ascii
[ SELECTED PAIR: ETH ]
    |
    v
+---v-------------------+
|  GRVT MAKER ORDER     | <--- Feature 5: captures maker rebates
|  - Side: BUY (Long)   |
|  - Type: LIMIT        |
|  - PostOnly: True     |
+---+-------------------+
    |
    v
+---v-------------------+       Scenario: Fill Monitoring
|   POLL FILL STATUS    | <--- Duration: Seconds to Minutes
|  (ClientOrderID)      |
+---+-------------------+
    |        |
    |        +---- [ UNFILLED ] ----> [ Cancel if price drifts ] ----> [ Re-try ]
    |
    v [ FILLED ]
    |
+---v-------------------+       Scenario: Immediate Hedge
|  x10 MARKET ORDER     | <--- Feature 6: Atomic execution
|  - Side: SELL (Short) |
|  - Size: EXACT FILL   |
|  - Type: MARKET       |
+---+-------------------+
    |
    v
+---v-------------------+       Feature 8: Persistence
|   SQLITE LOGGING      | <--- Logs Pair, Sides, Prices, Hold Seed
|   (TradeLogger)       |
+---+-------------------+
    |
    v
[ POSITION OPEN ]
```

---

## 3. Maintenance & Risk Sentinel
Once positions are open, three concurrent loops manage the "health" of the farm.

```ascii
[ POSITIONS RUNNING ]
    |
    +----[ LOOP A: SENTINEL ] (Every 60s)
    |       |
    |       v [ CHECK LIQUIDATION DISTANCE ]
    |       |
    |       +--- [ Distance < 10% ] ----> [ TELEGRAM: CRITICAL ALERT ] ----> [ REBELANCE ]
    |       +--- [ Distance > 10% ] ----> [ SLEEP ]
    |
    +----[ LOOP B: OI MAXIMIZER ] (Every Hour)
    |       |
    |       v [ GET ELAPSED TIME ]
    |       |
    |       +--- [ Elapsed < Random(48-96h) ] ----> [ HOLD FOR POINTS ]
    |       +--- [ Elapsed > Required ] ----> [ TRIGGER EXIT SEQUENCE ]
    |
    +----[ LOOP C: EQUITY DRIFT ] (Every 5 mins)
            |
            v [ CALC EQUITY SPLIT ]
            |
            +--- [ DRIFT > 30% ] ----> [ TELEGRAM: REBALANCE WARNING ]
            +--- [ DRIFT < 30% ] ----> [ OK ]
```

---

## 4. Special Scenarios & Triggers

### Scenario: Tuesday Reset (Feature 12)
Designed to handle specific airdrop mission requirements.
- **Trigger**: Every Tuesday at 00:00 UTC.
- **Feature**: WeeklyScheduler kicks in.
- **Action**: Sends a high-priority Telegram notification reminding the user to perform **10 manual missions** in the exchange UI to boost multipliers.

### Scenario: Funding Rate Flip (Risk Mitigation)
- **Trigger**: `MarketOptimizer.get_best_farming_pairs()` detects the current held pair's `net_cost` has spiked.
- **Feature**: Rebalance Alerts (Feature 15).
- **Action**: Dashboard highlights the pair in "Safe: False" state. User/Bot manual intervention to close and rotate.

### Scenario: Partial Fills
- **Logic**: If GRVT only fills 50% of the maker order, the `DeltaNeutralStrategy` logic is programmed to hedge **only that 50%**.
- **Result**: System remains delta-neutral even during low liquidity events.

---

## 5. Summary of Featured Scenarios

| Feature | Scenario | Trigger | Logic |
| :--- | :--- | :--- | :--- |
| **Sentinel** | High Volatility | Distance to Liq < 10% | Ping Telegram, Warning on Dash |
| **OI Maximizer**| Point Farming | Pos Open Duration | Randomized 48-96h hold (seeded) |
| **Discovery** | Market Shift | Periodic Scan | Map overlapping assets ETH, BTC, SOL |
| **Reset** | Weekly Mission | Tuesday 00:00 | Telegram Reminder for manual trades |
| **Rebalance** | PnL Drift | Equity Imbalance > 30%| Alert to move USDT between DEXs |

---
*Document Version: 1.0.0 (Archival)*

---

# DNAF V2: Pro Terminal Architecture (Current)

This section details the hardened "Pro Terminal" implementation, focusing on atomic execution reliability, universal quantization, and platform-synchronized metrics.

## 🏛 Mermaid State Flow

```mermaid
graph TD
    subgraph "Execution: Atomic Maker-Taker"
        A[Start Trade: ETH] --> B{Discovery}
        B -->|Fetch Precision| C[Quantize Size: GRVT Step]
        C --> D[Place 'PostOnly' Limit on GRVT]
        D --> E[Monitoring Loop]
        E -->|Fill Detected?| F[Calc Delta Fill]
        F --> G[Quantize Delta: EXT Step]
        G --> H[Market Hedge on Extended]
        H --> I[Telegram Alert + Log DB]
        I --> J{Entire Order Filled?}
        J -->|No| E
        J -->|Yes| K[Done]
    end

    subgraph "Safety: Sentinel Loop"
        S1[Check Margin/Delta Stats] --> S2{Exceeds Threshold?}
        S2 -->|Yes| S3{Already Alerted?}
        S3 -->|No| S4[Supress Loop: active_alerts.add]
        S4 --> S5[Telegram Alert]
        S2 -->|No| S6{Below Hysteresis?}
        S6 -->|Yes| S7[active_alerts.discard]
    end
```

## 🛠 Pro Terminal Logic Upgrades

### 1. Atomic Partial-Fill Hedging
Unlike V1 (which waited for 100% fill), V2 monitors the **delta** fill. 
- If GRVT fills `0.05` ETH of a `1.0` order, V2 immediately fires a `0.05` Market Hedge on Extended.
- This results in a "Stair-Step" hedge that ensures Delta-Neutrality is maintained even during slow fill events.

### 2. Universal Quantization Engine
V2 eliminates hardcoded precision. It uses a snap-to-step algorithm:
- **Formula**: `QuantizedSize = round(RawSize / StepSize) * StepSize`
- **Dynamic Fetch**: The `StepSize` is fetched from exchange metadata (`min_size` on GRVT, `min_order_size_change` on EXT) right before the order is placed.
- **Strict Formatting**: Values are stringified to the exact `log10(step)` decimal places to satisfy strict API parsers.

### 3. Risk Sentinel with Hysteresis
To prevent "Alert Storms" near threshold boundaries:
- **Alert**: Triggers at $100 Drift / 80% Margin.
- **Hysteresis (Deadband)**: The alert only resets when drift falls below **$70 (70% of threshold)**.
- **Atomic Suppression**: The `active_alerts` state is updated *before* the Telegram network call to prevent race conditions from overlapping timer ticks.

### 4. Platform-Synchronized Metrics
To ensure 100% accuracy with exchange dashboards:
- **PnL**: Pulled directly from `unrealized_pnl` (GRVT) / `unrealised_pnl` (EXT).
- **Liq Price**: Pulled from `est_liquidation_price` (GRVT) / `liquidation_price` (EXT).
- **Update Frequency**: Every column (`Size`, `Side`, `Entry`) is refreshed on every heartbeat tick to handle position growth/decay.

---
*Document Version: 2.1.0 (Current Pro Terminal)*

---

# DNAF V3: Bulletproof Monitoring & Self-Diagnosis (Planned)

To ensure the bot is truly "Set and Forget," V3 introduces an autonomous diagnostic layer that removes the burden of manual verification from the user.

## 🏛 Mermaid State Flow: V3 Autonomous Loop

```mermaid
graph TD
    A[Bot Runtime] --> B{Heartbeat Check}
    B -->|Every 60s| C[Shadow Monitor: API Audit]
    B -->|Every 5m| D[DB Reconciler: Trade Audit]
    
    C --> C1{Mismatches?}
    C1 -->|Yes| C2[Auto-Hedge / Emergency Alert]
    C1 -->|No| C3[Update Health Metrics]

    D --> D1{Missing Trades?}
    D1 -->|Yes| D2[Backfill DB from Exchange History]
    D1 -->|No| D3[Update PnL Accuracy]

    subgraph "Audit Scopes"
        C1 -.- Scope1[Delta-Neutral Verification: Sum Size ≈ 0]
        C1 -.- Scope2[Ghost Order Detection: Check Books]
        D1 -.- Scope3[Trade Reconciliation: Match Order IDs to DB]
    end
```

## 🛠 V3 Bulletproof Features

### 1. Shadow Monitor (Exchange Truth)
A secondary monitoring loop that bypasses the bot's internal state variables to query exchange APIs directly.
- **Delta-Neutral Audit**: Verifies that `GRVT Size + Extended Size ≈ 0`. If a mismatch is detected (e.g., late fill or failed hedge), it triggers a high-priority "Desync Alert."
- **Ghost Order Guard**: Checks for "Zombies"—orders that exist on the exchange but are ignored by the bot's tracking.

### 2. Latency & Execution Auditing
V3 audits the **time-gap** between a Maker fill and a Taker hedge.
- **Slippage Audit**: Calculates the "Leg Gap" (Price slippage between the two sides).
- **Auto-Tuning**: If slippage consistently exceeds 0.2% due to network latency, the engine can suggest adjusting Maker order placement to be more conservative.

### 3. Heartbeat & API Health
Monitors the "Signals" of the exchange connections.
- **Rate Limit Tracking**: Monitors for `429 Too Many Requests` status codes and slows down polling automatically to prevent bans.
- **Websocket Stability**: Tracks "Silent Drops" where the UI stays open but the price feed stops updating. Triggers an auto-reconnect if data age exceeds 30 seconds.

### 4. Database Reconciliation
Ensures the local record is the "Source of Truth."
- **Backfill Engine**: Every hour, the bot cross-checks its local SQLite `trades` table against the Exchange's Trade History API.
- **PnL Logic Protection**: If a manual trade was made in the browser, the bot detects the position change, logs it, and updates the PnL starting point to match the new Weighted Average Price.

### 5. Environment Mode Enforcement
A hard "Safety Pin" for configuration.
- **Env Cross-Check**: On boot, the bot verifies that the `ENV` setting matches the Stark Key format (e.g., checking for Testnet signatures vs Mainnet).
- **Refusal to Boot**: The bot will refuse to connect if it suspects a Mainnet Key is being used in a Testnet environment, preventing accidental fund loss.

---
*Document Version: 3.0.0 (Roadmap for Bulletproof Reliability)*
