# PRD: Telegram Trading Interface (Remote Operator)

## 1. Objective
To extend the DNAF system with a secure, interactive Telegram bot that allows the user to monitor, open, and close trades remotely without needing access to the TUI (Terminal User Interface) or VPS terminal.

## 2. Target Users
*   **Tyler (Admin)** - Primary operator who needs to manage trades on-the-go.

## 3. Core Features
### 3.1 Status Monitoring (`/status`)
*   Fetch live metrics from `RiskConsolidator`.
*   Display: Total Equity, Net Delta, Current UPL, and a list of active positions.
*   Security: Only respond if the request comes from the configured `TELEGRAM_CHAT_ID`.

### 3.2 Dynamic Trade Execution (`/trade [ASSET] [SIZE]`)
*   Fetch live funding rates for both DEXs and calculate Net APY.
*   Interactive Confirmation: The bot replies with the trade details **AND the Net Funding APY** + Daily Est. Profit. 
*   User must click "CONFIRM" to proceed.

### 3.3 Funding Discovery (`/rates`)
*   Poll all overlapping pairs on GRVT and Extended.
*   Display a ranked list of the top 5 highest Net APY opportunities.
*   Format: `ASSET: Net APY (G: % | E: %)`

### 3.3 Remote Unwind (`/close [ASSET]`)
*   Identify positions for the specified asset.
*   Execute a "Hardened Unwind" (Maker-only toggle supported).
*   Interactive Confirmation: Confirming the unwind to prevent accidental triggers.

### 3.4 Security \& Authentication
*   **Admin-only**: Hard-coded verification against `TELEGRAM_CHAT_ID`.
*   **Command Sanitization**: Reject invalid asset names or excessive sizes.
*   **Audit Logging**: Every command and execution result must be logged to the SQLite database.

## 4. User Stories
### 4.1 Real-time Audit
**As a trader**, I want to send `/status` while I'm away from my computer so that I can ensure my net delta is balanced and my UPL is within expected range.
*   **Acceptance Criteria**: Bot replies with a formatted message containing Equity, Delta, and a list of open tickers.

### 4.2 On-the-Go Opportunity
**As a trader**, I want to open an ETH trade when I see a price spike so that I can capture high funding rates immediately.
*   **Acceptance Criteria**: User sends `/trade eth 1.0`, bot prompts for confirmation, user clicks "YES", and bot executes the atomic leg logic.

### 4.3 Emergency Closure
**As a trader**, I want to close my BERA position immediately if I see high volatility warnings on my phone.
*   **Acceptance Criteria**: User sends `/close bera`, bot identifies both legs and executes the hardened closure logic, reporting back the execution status.

## 5. Technical Architecture
*   **Listener**: Implement an `Asyncio` background task using `python-telegram-bot` or polling the `getUpdates` API.
*   **Shared Logic**: The Telegram module must import methods from `cli_terminal.py` (or refactor shared logic into `dnaf.core.execution`) to ensure the *exact same* safety checks and retry loops are used.
*   **Logging**: Commands are stored in a new `telegram_cmds` table in the database.

## 6. Success Metrics
*   **Command Latency**: <1 second respond time to the initial command.
*   **Execution Safety**: ZERO unintentional trades.
*   **Availability**: 100% uptime on the listener while the main bot is running.
