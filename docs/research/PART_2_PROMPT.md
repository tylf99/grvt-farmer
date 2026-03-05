# Project Context: DNAF (Delta-Neutral Algo Farmer)

## Objective
Build a robust, terminal-based trading bot that farms funding rates and airdrop points across **GRVT** (Central Limit Order Book) and **Extended** (Synthetix-based) decentralized exchanges. The system must be delta-neutral, holding opposing positions to capture funding fees without exposure to price movements.

## Current State
- **Core Logic:** Functional.
    - `dnaf/` contains connectors, auth, database, and specific strategy logic.
    - Checks funding rates, identifies arbitrage opportunities (`optimizer.py`), and executes trades.
- **UI:** Migrated from Streamlit to a **Textual CLI (`cli_terminal.py`)**.
    - **Status:** The CLI is built but unstable. Live data streaming (PnL, Mark Price, Liquidation Price) is failing on the user's machine (Testnet env).
    - **Known Error:** The `GRVTClient` was calling improper SDK methods for ticker data, causing crashes.
- **Database:** Local SQLite (`dnaf_trades.db`) stores trade history.

## Critical Task List for Next Session
1.  **Fix CLI Data Stream:**
    - The `cli_terminal.py` is failing to stream live prices reliability.
    - Debug `update_ticker` loop. Ensure `GRVTClient.get_ticker` calls the correct SDK method (`ticker_v1` or `get_ticker_v1` - check `pysdk` source carefully).
    - Ensure PnL calculation handles "Long" vs "Short" logic correctly from the active position data.
2.  **Verify SDK Integration:**
    - The user keeps hitting `AttributeError` on SDK methods. 
    - **Action:** Create a small, isolated script `verify_sdk.py` to print all available methods on `GrvtRawAsync` and `ExtendedClient` to stop guessing method names.
3.  **Implement Trade Management:**
    - Allow `<Space>` to pause the stream.
    - Allow closing positions directly from the CLI (add logic to `action_close_selected`).
4.  **Delta Monitoring:**
    - Ensure the "Net Delta" metric at the top of the CLI is accurate and alerts (turns red) if the portfolio drifts from neutrality.

## Tech Stack
- **Language:** Python 3.12+
- **Frameworks:** `Textual` (CLI), `aiohttp`/`httpx` (Async Requests), `pysdk` (GRVT), `x10-python-sdk` (Extended).
- **Environment:** Mac OS, usually running in a `venv`.

## Files of Interest
- `cli_terminal.py`: The main entry point for the UI.
- `dnaf/connectors/grvt_client.py`: Wrapper for GRVT SDK.
- `dnaf/connectors/extended_client.py`: Wrapper for Extended SDK.
- `dnaf/strategy/optimizer.py`: Logic for finding best yields.

## Instruction to Agent
"I am picking up the DNAF project. The previous developer set up the Textual CLI but left it in a broken state where the ticker and PnL weren't updating correctly due to SDK method mismatches. My first goal is to make `cli_terminal.py` rock solid and error-free."
