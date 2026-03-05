# GRVT Airdrop Farming Strategy Analysis

**Date:** 2026-01-12  
**Status:** Initial Analysis

---

## Executive Summary

The strategy proposed in your conversation with the LLM is **fundamentally sound**, but has some **critical gaps and optimizations** that could significantly improve ROI and reduce operational risk. Below is my analysis.

---

## ✅ What the Original Strategy Got Right

### 1. Cross-DEX Delta Neutral Strategy
- **Verdict: Correct approach.** Opening opposing positions on GRVT and Extended DEX is the safest way to farm without directional risk.
- **Why it works:** Different platforms = no Sybil detection risk. Your GRVT Long is hedged by an Extended Short.

### 2. Focus on Maker Orders for GRVT
- **Verdict: Optimal.** GRVT pays a **-0.01% maker rebate**, meaning you earn money by providing liquidity.
- **Impact:** Over $1M weekly volume, this nets you ~$100 in pure rebates.

### 3. Multi-Day Holding for OI Snapshots
- **Verdict: Correct.** GRVT takes **random snapshots** throughout the week to calculate Open Interest (OI) points.
- **Holding 48-96 hours minimum** ensures you capture multiple snapshots and earn the 15% OI point allocation.

### 4. UI vs API Point Differential
- **Verdict: Important.** UI trades earn **1.5-2x more points** than API trades. Doing 10 manual UI trades per week is worth the effort.

---

## ⚠️ Critical Issues & Concerns

### 1. "Taker Volume > Maker Volume" for Points
**The LLM missed this.** According to GRVT's Season 2.0 docs:

> *"Taker volume will earn more points than Maker volume"*

This creates a tension:
- **Maker orders = -0.01% rebate (earn money)**
- **Taker orders = pay fees BUT earn more points**

**Recommendation:** You need to calculate the **breakeven point** where the extra points from Taker orders exceed the cost of fees. This depends on:
- Total point pool size
- Your relative share of volume
- Expected token value at TGE

### 2. Legging Risk is SEVERELY Underestimated
The original strategy suggests:
1. Place limit order on GRVT
2. Wait for fill
3. Fire taker order on Extended

**Problem:** In a volatile market, the price can move 1-5% in the seconds between your GRVT fill and Extended execution. This "legging risk" can:
- Wipe out weeks of point farming
- Cause liquidation on the "winning" side

**Better Approach:**
```
Option A: Simultaneous Taker Orders
- Accept taker fees on BOTH exchanges
- Execute both legs within milliseconds
- Zero legging risk

Option B: Trailing Limit with Timeout
- Place limit on GRVT
- If not filled in 30 seconds, cancel and retry at market
- Upon fill, use aggressive limit (best bid/ask) on Extended
- If not filled in 2 seconds, market order
```

### 3. No Mention of Funding Rate Arbitrage
The original strategy treats funding rates as a "filter" (only enter if net positive). But funding rates are **the primary profit/loss driver in delta-neutral strategies**.

**Reality:**
- If GRVT Long pays 0.05% every 8 hours to Shorts
- And Extended Short pays 0.03% every 8 hours to Longs
- Net: You LOSE 0.02% every 8 hours = **0.18%/day = 5.4%/month**

This can easily exceed your airdrop value.

**Recommendation:** Build a **Funding Rate Dashboard** that:
- Tracks live funding on both DEXs
- Calculates net hourly cost
- Alerts when funding inverts (opportunity!)

### 4. Extended is on Starknet — Bridge Risk
Extended DEX operates on **Starknet**, a ZK rollup. This means:
- Bridging funds takes **10-30 minutes**
- Rebalancing between GRVT (zkSync) and Extended (Starknet) is slow
- In a flash crash, you may not be able to add margin in time

**Recommendation:** Keep at least **40% buffer margin** on each side, not 30%.

---

## 🔄 Recommended Strategy Improvements

### Phased Approach (Lower Complexity First)

#### Phase 1: Manual Delta Neutral (Week 1-2)
- Open positions manually on both DEXs
- Track PnL in a spreadsheet
- Learn the UI, understand fill rates, funding cycles
- **Goal:** Validate that it works before automating

#### Phase 2: Semi-Automated Monitoring (Week 3-4)
Build a simple Python script that:
- Polls positions from both APIs
- Calculates net PnL
- Alerts on Telegram if margin < 40% or funding > 0.1%/day
- **NO automated trading yet**

#### Phase 3: Full Automation (Month 2+)
- Add execution logic (limit + timeout + market fallback)
- Add rebalancing alerts
- Add new pair detection for altcoin bonuses

---

## 📊 Point Optimization Matrix

Based on GRVT Season 2.0 weights:

| Activity | Weight | Effort | Recommendation |
|----------|--------|--------|----------------|
| Trading Volume | 40% | High | Mix of UI (10 trades/week) + API maker orders |
| Open Interest | 15% | Low | Hold 3-7 days minimum |
| TVL | 15% | Low | Keep funds deposited, don't withdraw |
| Referrals | 20% | Medium | Invite active traders if possible |
| Liquidity Provision | 5% | High | Only if running MM bot |
| Liquidations | 5% | N/A | Don't optimize for this |

### Key Insight:
**Referrals are 20% of points!** If you can invite 2-3 active friends, you may earn more than grinding volume alone.

---

## 🛠️ Recommended Tech Stack

### Option A: Minimal (Recommended for Start)
```
Python 3.11+
├── ccxt (for Extended via generic connector)
├── grvt-sdk (official TypeScript → use via subprocess or port to Python)
├── sqlite3 (local trade log)
├── python-telegram-bot (alerts)
└── schedule (for periodic checks)
```

### Option B: Production-Ready
```
Python 3.11+
├── FastAPI (internal API for position management)
├── Redis (caching prices, rate limits)
├── PostgreSQL (audit trail)
├── Streamlit (dashboard)
├── Docker Compose (deployment)
└── n8n (Telegram/Discord alerts)
```

---

## 💰 Capital Allocation Recommendation

| Total Capital | GRVT Allocation | Extended Allocation | Buffer |
|---------------|-----------------|---------------------|--------|
| $20,000 | $8,000 | $8,000 | $4,000 |
| $50,000 | $20,000 | $20,000 | $10,000 |
| $100,000 | $40,000 | $40,000 | $20,000 |

**Buffer Purpose:** Cover unexpected margin calls, bridge delays, or funding rate spikes.

---

## ⚖️ Alternative Strategies to Consider

### Alternative 1: GRVT GLP (Grvt Liquidity Provider)
GRVT offers an **official delta-neutral strategy** called GLP:
- You deposit USDC
- Protocol automatically market-makes
- ~10% APY + points

**Pros:**
- Zero effort
- No legging risk
- Still earns TVL points (15%)

**Cons:**
- Lower volume points (you're not trading)
- Trust the protocol's MM algorithm

### Alternative 2: Single-DEX Maker Bot
Instead of cross-DEX hedging, run a market-making bot **only on GRVT**:
- Quote both sides (bid/ask)
- Capture maker rebates
- Earn Liquidity Provision points (5%)

**Pros:**
- Simpler architecture
- Maker rebates are guaranteed

**Cons:**
- NOT delta-neutral (directional risk if fills are imbalanced)
- Requires sophisticated order management

### Alternative 3: Multi-DEX Point Stacking
Farm GRVT AND Extended simultaneously:
- Open Long on GRVT (hedge Short on Hyperliquid)
- Open Long on Extended (hedge Short on dYdX)
- Earn points on 2 platforms with 4 positions

**Pros:**
- Double the airdrop exposure

**Cons:**
- 4x the complexity
- 4x the capital requirement

---

## 🎯 My Recommendation

### For Your First Build:

1. **Start with Phase 1 (Manual Trading)**
   - Open a small position ($1-2k) on each DEX
   - Hold for 1 week, observe
   - Calculate actual fees, funding, and point accrual

2. **Build the Monitoring Script First**
   - Don't automate execution until you understand the edge cases
   - Focus on PnL tracking, margin alerts, funding rate tracking

3. **Consider GLP for Part of Your Capital**
   - If you have $50k+, putting $20k into GLP and $30k into manual delta-neutral is a good hybrid

4. **Don't Over-Engineer**
   - The original PRD has 15+ modules — most are unnecessary for Phase 1
   - Start with 3 modules: Connector, Position Monitor, Alerter

---

## Next Steps

If you want to proceed, I recommend:

1. **Verify the numbers:** Check current GRVT/Extended funding rates and fees
2. **Define MVP scope:** What's the minimum script that provides value?
3. **Start coding:** I can help build the monitoring layer first

Let me know which direction you'd like to go!
