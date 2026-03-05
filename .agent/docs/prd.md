<img src="https://r2cdn.perplexity.ai/pplx-full-logo-primary-dark%402x.png" style="height:64px;margin-right:32px"/>

# Product Requirements Document: Delta-Neutral Airdrop Farmer (DNAF)

| Metadata | Details |
| :-- | :-- |
| **Project Name** | Delta-Neutral Airdrop Farmer (DNAF) |
| **Status** | Approved for Development |
| **Owner** | Tyler |
| **Version** | 2.1 (Testnet-First \& API-Reference Update) |
| **Target DEXs** | GRVT (Primary - Reward Target), Extended (Secondary - Hedge Leg) |

## 1. Problem Statement

Farming perp DEX airdrops manually is capital-inefficient and high-risk. Users face "wash trading" detection and "legging risk" (price movement between trades) if they try to be delta-neutral manually. Static trading also misses high-multiplier altcoin rewards and results in high funding costs.[^1][^2][^3][^4]

## 2. Success Metrics

* **Net Cost of Farming:** $\leq 0$ (Targeting profit via GRVT’s -0.01% maker rebates and positive net funding arbitrage).[^5][^6]
* **Point Capture:** Maintain a Top 10% leaderboard position by maximizing the 15% OI and 15% TVL weightings.[^3]
* **Safety:** Zero liquidations of the \$20k–\$100k equity pool across a 12-month farming cycle.[^7]


## 3. Deployment Workflow (Mandatory)

Development must follow a **Testnet-First** approach. The script must be fully validated in the sandbox before any mainnet credentials are provided.

1. **Phase 1 (Sandbox):** Develop and run the bot on **GRVT Testnet** and **Extended Testnet**.[^8][^9]
2. **Phase 2 (Stress Test):** Execute 100+ delta-neutral pairs to verify that the "Asynchronous Hedge" fills in <500ms and that the "Liquidation Sentinel" triggers on test funds.
3. **Phase 3 (Mainnet):** Upon 100% success rate and manual approval, swap environment variables to Mainnet endpoints.

## 4. API Reference Table

| DEX | Environment | API Documentation \& Base URL |
| :-- | :-- | :-- |
| **GRVT** | **Testnet** | [api-docs.grvt.io](https://api-docs.grvt.io) / `edge.testnet.grvt.io` [^8] |
| **GRVT** | **Mainnet** | [api-docs.grvt.io](https://api-docs.grvt.io) / `edge.grvt.io` [^8] |
| **Extended** | **Testnet** | [api.docs.extended.exchange](https://api.docs.extended.exchange) / `api.starknet.sepolia.extended.exchange` [^9] |
| **Extended** | **Mainnet** | [api.docs.extended.exchange](https://api.docs.extended.exchange) / `api.extended.exchange` [^9] |

## 5. Functional Specifications

### 5.1 Discovery \& Pair Filtering (The "Brain")

* **Multi-Pair Cross-Referencing:** Poll both DEX APIs to find overlapping trading pairs beyond BTC/ETH (e.g., SOL, SUI, APT).[^10][^11]
* **Dynamic Funding Arbitrage:** Calculate the "Net Carrying Cost" for all overlapping pairs to ensure net funding is $\geq -0.05\%/\text{day}$.[^4][^12]
* **Point Multiplier Filter:** Prioritize pairs identified by GRVT as "Altcoins" or "Newly Listed (<24h)".[^3]


### 5.2 Execution Engine

* **Maker-First Entry:** Place Limit orders on GRVT to capture negative maker fees. Only execute the hedge once a fill is detected.[^13][^5]
* **Asynchronous Hedge Trigger:** Fire a Taker/Market order on Extended within <500ms of a GRVT fill to minimize legging risk.[^14][^1]


### 5.3 Farming Optimization

* **OI Snapshot Maximizer:** Positions held for randomized intervals (48–96 hours) to capture GRVT's random weekly snapshots.[^15][^3]
* **The "Tuesday Reset" Protocol:** Automate notification to perform 10 manual UI trades every Tuesday to unlock the \$100k interest tier.[^16]


## 6. Technical Specifications

* **Tech Stack:** Python 3.10+, `ccxt` library (or `grvt-pysdk`), SQLite for trade logging, and n8n/Telegram for alerting.[^17][^18]
* **Auth Methods:** GRVT requires EIP-712 signing + Session Cookies; Extended requires API Key + Stark Key + Vault ID.[^9][^8]
* **Liquidation Sentinel:** High-frequency polling of `distance_to_liquidation`. Emergency exit triggered if distance <10%.[^19]


## 7. User Stories \& Acceptance Criteria

| User Story | Acceptance Criteria |
| :-- | :-- |
| **As a developer**, I want to test with fake funds. | The bot successfully claims 100k Test USDT on GRVT and 1k Test USDC on Extended faucets [^20][^9]. |
| **As a farmer**, I want to enter a trade with zero fee. | The bot successfully places a GRVT Limit order and receives a -0.01% rebate upon fill [^5]. |
| **As a farmer**, I want to protect my \$100k. | The bot triggers a 50% position reduction if price volatility exceeds 15% in 4 hours [^7]. |

<div align="center">⁂</div>

[^1]: https://tradewiththepros.com/delta-neutral-trading-setups/

[^2]: https://tradefundrr.com/delta-neutral-trading-strategies/

[^3]: https://help.grvt.io/en/articles/12332040-live-rewards-season-2-0

[^4]: https://github.com/ksmit323/funding-rate-arbitrage

[^5]: https://icoda.io/referral-codes/grvt/

[^6]: https://x.com/AlphaLab_Web3/status/2009832071800467838

[^7]: https://www.youtube.com/watch?v=R43AI55OJnw

[^8]: https://api-docs.grvt.io

[^9]: https://api.docs.extended.exchange

[^10]: https://www.mexc.com/news/163583

[^11]: https://icoda.io/blog/perpetual-dex-platforms/

[^12]: https://p2p.army/en/futures/funding

[^13]: https://signals.coincodecap.com/best-dex-perps-fees-compared

[^14]: https://www.perpscope.com/fees/extended

[^15]: https://www.binance.com/en/square/post/33034112473881

[^16]: https://help.grvt.io/en/articles/12552851-earn-while-you-trade-with-earn-on-equity

[^17]: https://github.com/L9T-Development/Perp-Dex-Trading-Bot

[^18]: https://pypi.org/project/grvt-pysdk/

[^19]: https://help.grvt.io/en/articles/10255070-what-s-the-liquidation-process-on-grvt

[^20]: https://www.youtube.com/watch?v=ObB1HbAXJcs

