# How does Grvt’s Fee Model work?

Updated over 2 months ago

Table of contents

[Fee Tiers](https://help.grvt.io/en/articles/9614699-how-does-grvt-s-fee-model-work#h_31e8dfc984)[Types of Fees](https://help.grvt.io/en/articles/9614699-how-does-grvt-s-fee-model-work#h_40c4f34de5)

Grvt uses a 9-tier model to classify users based on their total assets and trading volume in USD.

To be eligible for a specific tier, an account must meet ANY of the following conditions:

- 30-day Trading Volume (in USD) > A given threshold

- 30-day Option Trading Volume (in USD) > A given threshold

- Total Asset in USD > A given threshold


**Note:** Tiers are updated daily at 8 am UTC. A snapshot of the Total Asset Value, recent 30-day Future trading volume, and 30-day option trading volume is taken to determine tier upgrades or downgrades.

# Fee Tiers

|     |     |     |     |     |
| --- | --- | --- | --- | --- |
|  | **Maker** | **Taker** | **30D Trading Volume (USD)** | **Total Asset in USD** |
| **Level 1** | -0.0001% | 0.045% | $0 | n.a. |
| **Level 2** | -0.0004% | 0.042% | $100,000 | 100,000 |
| **Level 3** | -0.0008% | 0.039% | $500,000 | 200,000 |
| **Level 4** | -0.001% | 0.037% | $1,000,000 | 500,000 |
| **Level 5** | -0.0015% | 0.034% | $10,000,000 | 1,000,000 |
| **Level 6** | -0.002% | 0.032% | $50,000,000 | 2,000,000 |
| **Level 7** | -0.0023% | 0.029% | $100,000,000 | 5,000,000 |
| **Level 8** | -0.0025% | 0.026% | $300,000,000 | 10,000,000 |
| **Level 9** | -0.003% | 0.024% | $600,000,000 | 20,000,000 |

# **Types of Fees**

|     |     |     |
| --- | --- | --- |
|  | **Definition** | **Calculation** |
| **Trading fees** | Charges based on the tier and side (taker or maker) of the trade. | _Position Size \* Trade Price \* Fee Percentage (Taker or Maker)_ |
| **Withdrawal fees** | Charged to cover the gas cost of on-chain withdrawals. These fees are flat rates and not percentage-based.<br>We are working to make this cheaper with alternatives soon. | _Ethereum: 15 USDT_<br>​<br>Arbitrum One: 1.01 USDT<br>​<br>BNB Smart Chain: 1.01 USDT<br>​<br>Solana: 1.5 USDT<br>​<br>Tron: 1.4 USDT |

**Note:**

- There is not a separate minimum withdrawal amount set but effectively it is equal to the withdrawal fee as all withdrawal amounts should cover the withdrawal fee in order to be processed.


* * *

Related Articles

[What are the margin requirements on Grvt?](https://help.grvt.io/en/articles/10255049-what-are-the-margin-requirements-on-grvt) [GRVT Strategies Core Concepts](https://help.grvt.io/en/articles/11424466-grvt-strategies-core-concepts) [What's the Grvt Ambassador Program?](https://help.grvt.io/en/articles/12520071-what-s-the-grvt-ambassador-program) [Grvt Liquidity Provider (GLP)](https://help.grvt.io/en/articles/12760192-grvt-liquidity-provider-glp) [The Wokers x Grvt Volume Trading Competition](https://help.grvt.io/en/articles/13183815-the-wokers-x-grvt-volume-trading-competition)

