import asyncio
import logging
import random
from datetime import datetime, timezone
from typing import List, Dict, Any, Tuple
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient

logger = logging.getLogger(__name__)

class MarketOptimizer:
    def __init__(self, grvt_client: GRVTClient, ext_client: ExtendedClient):
        self.grvt_client = grvt_client
        self.ext_client = ext_client

    async def get_overlapping_pairs(self) -> List[Dict[str, str]]:
        """
        Feature 9: Pair Discovery
        Finds instruments available on both GRVT and Extended. 
        Returns a list of pairs with normalized mapping.
        """
        logger.info("Discovering overlapping pairs...")
        
        # Fetch GRVT instruments
        await self.grvt_client._ensure_instruments()
        grvt_instruments = self.grvt_client.instruments
        
        # Fetch Extended markets
        ext_markets = await self.ext_client.get_markets()
        ext_names = {m.name: m for m in ext_markets}
        
        overlaps = []
        for g_name, g_inst in grvt_instruments.items():
            # Standardizing GRVT (SYMBOL_USDT_Perp) to Extended (SYMBOL-USD)
            symbol = g_name.split("_")[0]
            ext_match_name = f"{symbol}-USD"
            
            if ext_match_name in ext_names:
                overlaps.append({
                    "grvt_instrument": g_name,
                    "ext_market": ext_match_name,
                    "symbol": symbol
                })
        
        logger.info(f"Found {len(overlaps)} overlapping pairs.")
        return overlaps

    async def get_best_farming_pairs(self) -> List[Dict[str, Any]]:
        """
        Feature 10: Funding Arbitrage
        Ranks overlapping pairs by net carrying cost.
        Filters out pairs with insufficient liquidity on either exchange.
        """
        pairs = await self.get_overlapping_pairs()
        scored_pairs = []
        
        logger.info(f"Analyzing funding rates for {len(pairs)} pairs...")
        
        # Minimum liquidity requirements
        MIN_BID_ASK = 0.001  # Must have non-zero bid/ask
        
        for p in pairs:
            try:
                # === LIQUIDITY CHECK ===
                # Check Extended liquidity first (most likely to be illiquid)
                ext_ticker = await self.ext_client.get_ticker(p["ext_market"])
                ext_bid = float(ext_ticker.get('bid', 0) or 0)
                ext_ask = float(ext_ticker.get('ask', 0) or 0)
                
                if ext_bid < MIN_BID_ASK or ext_ask < MIN_BID_ASK:
                    logger.warning(f"Skipping {p['symbol']}: EXT has no liquidity (bid={ext_bid}, ask={ext_ask})")
                    continue
                
                # Check GRVT liquidity
                grvt_ticker = await self.grvt_client.get_ticker(p["grvt_instrument"])
                grvt_bid = float(grvt_ticker.get('bid', 0) or 0)
                grvt_ask = float(grvt_ticker.get('ask', 0) or 0)
                
                if grvt_bid < MIN_BID_ASK or grvt_ask < MIN_BID_ASK:
                    logger.warning(f"Skipping {p['symbol']}: GRVT has no liquidity (bid={grvt_bid}, ask={grvt_ask})")
                    continue
                
                # === FUNDING RATE ANALYSIS ===
                # Fetch funding rates
                g_data = await self.grvt_client.get_funding_rate(p["grvt_instrument"])
                ext_fr = float(await self.ext_client.get_funding_rate(p["ext_market"]))
                
                if g_data:
                    g_rate = float(g_data.get('rate', 0))
                    g_interval = int(g_data.get('interval', 8))
                    grvt_fr_1h = g_rate / g_interval
                else:
                    g_rate = 0
                    g_interval = 8
                    grvt_fr_1h = 0
                
                # Direction 1: Long GRVT / Short EXT
                # We pay GRVT, receive EXT. Net = ext_fr - grvt_fr_1h
                yield_a = ext_fr - grvt_fr_1h
                
                # Direction 2: Short GRVT / Long EXT
                # We receive GRVT, pay EXT. Net = grvt_fr_1h - ext_fr
                yield_b = grvt_fr_1h - ext_fr
                
                if yield_a >= yield_b:
                    best_dir = "LONG_GRVT_SHORT_EXT"
                    max_yield = yield_a
                else:
                    best_dir = "SHORT_GRVT_LONG_EXT"
                    max_yield = yield_b

                # Annualized APYs for individual platforms
                grvt_apy = grvt_fr_1h * 24 * 365 * 100
                ext_apy = ext_fr * 24 * 365 * 100

                # === OPEN INTEREST ANALYSIS ===
                g_price = grvt_ticker.get("last_price", 0)
                g_oi_usd = grvt_ticker.get("open_interest", 0) * g_price
                e_oi_usd = ext_ticker.get("open_interest", 0)

                scored_pairs.append({
                    **p,
                    "grvt_fr": float(g_rate),
                    "grvt_interval": g_interval,
                    "grvt_apy": grvt_apy,
                    "ext_fr": float(ext_fr),
                    "ext_apy": ext_apy,
                    "best_direction": best_dir,
                    "net_cost": float(-max_yield), # cost is negative yield
                    "max_apy": float(max_yield * 24 * 365 * 100),
                    "is_safe": float(-max_yield) < 0.00005,
                    "ext_bid": ext_bid,
                    "ext_ask": ext_ask,
                    "grvt_oi": float(g_oi_usd),
                    "ext_oi": float(e_oi_usd),
                })
            except Exception as e:
                logger.warning(f"Failed to score pair {p['symbol']}: {e}")
                
        # Sort by Max APY descending
        scored_pairs.sort(key=lambda x: x["max_apy"], reverse=True)
        return scored_pairs

    def should_close_position(self, opened_at: datetime, min_hours: int = 48, max_hours: int = 96) -> bool:
        """
        Feature 11: OI Maximizer
        Checks if a position has been held for a randomized duration.
        """
        now = datetime.now(timezone.utc)
        
        # Use a stable seed based on opening time to ensure consistent decisions
        # for a specific position across bot restarts.
        random.seed(opened_at.timestamp())
        required_hours = random.randint(min_hours, max_hours)
        
        # Reset seed to avoid affecting other parts of the bot
        random.seed()
        
        elapsed_hours = (now - opened_at).total_seconds() / 3600
        logger.debug(f"Position held for {elapsed_hours:.2f}h. Required: {required_hours}h.")
        
        return elapsed_hours >= required_hours

    def check_rebalance(self, grvt_equity: float, ext_equity: float, threshold: float = 0.30) -> Tuple[bool, str]:
        """
        Feature 15: Rebalance Alerts
        Calculates equity drift and alerts if it exceeds threshold.
        """
        if grvt_equity + ext_equity == 0:
            return False, ""
            
        # Target is 50/50 split (0.5 weight each)
        grvt_weight = grvt_equity / (grvt_equity + ext_equity)
        drift = abs(grvt_weight - 0.5) * 2 # Normalized to 0-1 (e.g. 0.3 means 65/35 split)
        
        is_imbalanced = drift > threshold
        
        msg = ""
        if is_imbalanced:
            direction = "GRVT Heavy" if grvt_equity > ext_equity else "EXT Heavy"
            msg = f"⚠️ Equity Imbalance Detected ({drift:.1%}). {direction}. Consider rebalancing funds."
            
        return is_imbalanced, msg

    def calculate_net_position_pnl(self, legs: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
        """
        Calculates the combined 'bottom line' for a hedged position.
        Accounting for:
        1. Unrealized PnL (Mark-to-Market)
        2. Realized PnL (Fees & Funding paid/received)
        3. Estimated Exit Fees (Platform-specific Taker fees)
        """
        if "GRVT" not in legs or "EXT" not in legs:
            return {"net_pnl": 0.0, "is_profitable": False}
        
        g = legs["GRVT"]
        e = legs["EXT"]
        
        # 1. Sum current PnL (including settled funding/fees already in 'realized')
        current_pnl = (g.get('pnl',0) + g.get('realized',0)) + (e.get('pnl',0) + e.get('realized',0))
        
        # 2. Estimate Exit Costs
        # GRVT Taker: 0.045% (4.5 bps)
        # EXT Taker: 0.0225% (2.25 bps)
        g_notional = g.get('mark', 0) * g.get('size', 0)
        e_notional = e.get('mark', 0) * e.get('size', 0)
        
        est_exit_fee = (g_notional * (4.5 / 10000)) + (e_notional * (2.25 / 10000))
        
        net_profit = current_pnl - est_exit_fee
        
        return {
            "pnl_raw": current_pnl,
            "exit_fee_est": est_exit_fee,
            "net_profit": net_profit,
            "is_profitable": net_profit > 0
        }

    async def calculate_smart_direction(self, grvt_instrument: str, ext_market: str) -> Dict[str, str]:
        """
        Determines which platform should be Long vs Short to maximize funding yield.
        Returns {'grvt': 'BUY'|'SELL', 'ext': 'BUY'|'SELL'}
        """
        g_data = await self.grvt_client.get_funding_rate(grvt_instrument)
        ext_fr = float(await self.ext_client.get_funding_rate(ext_market))
        
        # Normalize GRVT to 1h
        if g_data:
            g_rate = float(g_data.get('rate', 0))
            g_interval = int(g_data.get('interval', 8))
            grvt_fr_1h = g_rate / g_interval
        else:
            grvt_fr_1h = 0

        # Scenario 1: Long GRVT / Short Ext
        # Receive Ext (ext_fr) - Pay GRVT (grvt_fr_1h)
        yield_a = ext_fr - grvt_fr_1h
        
        # Scenario 2: Short GRVT / Long Ext
        # Receive GRVT (grvt_fr_1h) - Pay Ext (ext_fr)
        yield_b = grvt_fr_1h - ext_fr
        
        if yield_a >= yield_b:
            return {"grvt": "BUY", "ext": "SELL", "yield": yield_a}
        else:
            return {"grvt": "SELL", "ext": "BUY", "yield": yield_b}

    def estimate_liquidation_price(self, entry_price: float, leverage: float, side: str) -> float:
        """
        Approximate liquidation price. 
        Formula: Entry * (1 - 1/Lev) for Long, Entry * (1 + 1/Lev) for Short.
        Note: Actual DEX logic varies slightly based on maintenance margin.
        """
        if leverage <= 1:
            return 0.0 if side == "BUY" else entry_price * 10
            
        maintenance_margin = 0.05 # Conservative 5%
        if side == "BUY":
            return entry_price * (1 - (1/leverage) + maintenance_margin)
        else:
            return entry_price * (1 + (1/leverage) - maintenance_margin)

    async def usd_to_size(self, grvt_instrument: str, usd_amount: float) -> float:
        """
        Converts USD amount to asset size based on current market price.
        """
        ticker = await self.grvt_client.get_ticker(grvt_instrument)
        price = ticker.get("last_price") or 1.0
        return usd_amount / price

    async def get_pair_metadata(self, symbol: str) -> Dict[str, Any]:
        """
        Aggregates price, funding, and leverage limits for a specific symbol.
        Used for dynamic UI updates.
        """
        grvt_inst = f"{symbol}_USDT_Perp"
        ext_mkt = f"{symbol}-USD"
        
        try:
            ticker = await self.grvt_client.get_ticker(grvt_inst)
            g_data = await self.grvt_client.get_funding_rate(grvt_inst)
            ext_fr = float(await self.ext_client.get_funding_rate(ext_mkt))
            grvt_lev = await self.grvt_client.get_leverage_limit(grvt_inst)
            ext_lev = await self.ext_client.get_leverage_limit(ext_mkt)
            
            direction = await self.calculate_smart_direction(grvt_inst, ext_mkt)
            
            # Use rate from dict for metadata
            g_rate = float(g_data.get('rate', 0)) if g_data else 0
            
            return {
                "symbol": symbol,
                "price": ticker["last_price"],
                "bid": ticker["bid"],
                "ask": ticker["ask"],
                "grvt_fr": float(g_rate),
                "ext_fr": float(ext_fr),
                "max_leverage": min(grvt_lev, ext_lev),
                "smart_direction": direction
            }
        except Exception as e:
            logger.error(f"Error fetching metadata for {symbol}: {e}")
            return {}
    async def get_top_oi_assets(self) -> List[Dict[str, Any]]:
        """
        Fetches and ranks all assets by Open Interest in USD.
        Aggregates data from both GRVT and Extended. 
        Filters out BTC, ETH, SOL and ranks by (OI / Spread).
        """
        logger.info("Fetching Open Interest data for all overlapping pairs...")
        pairs = await self.get_overlapping_pairs()
        
        # Filter out Majors as requested
        exclude_majors = {"BTC", "ETH", "SOL"}
        pairs = [p for p in pairs if p["symbol"] not in exclude_majors]
        
        results = []
        
        async def fetch_metrics(p):
            try:
                # Concurrent fetching for specific pair
                grvt_ticker, ext_ticker, g_fr_data, ext_fr = await asyncio.gather(
                    self.grvt_client.get_ticker(p["grvt_instrument"]),
                    self.ext_client.get_ticker(p["ext_market"]),
                    self.grvt_client.get_funding_rate(p["grvt_instrument"]),
                    self.ext_client.get_funding_rate(p["ext_market"])
                )
                
                # Annualize Funding Rates
                g_rate = float(g_fr_data.get('rate', 0)) if g_fr_data else 0.0
                g_interval = int(g_fr_data.get('interval', 8)) if g_fr_data else 8
                grvt_apy = (g_rate / g_interval) * 24 * 365 * 100
                ext_apy = float(ext_fr) * 24 * 365 * 100
                
                # OI conversion logic:
                # GRVT OI is in base units (e.g. BTC) -> multiply by mark price
                # EXT OI is already in notional USD -> use as is
                g_price = grvt_ticker.get("last_price", 0)
                e_price = ext_ticker.get("last_price", 0)
                
                g_oi_usd = grvt_ticker.get("open_interest", 0) * g_price
                e_oi_usd = ext_ticker.get("open_interest", 0) # Already USD notional on Extended
                
                total_oi_usd = g_oi_usd + e_oi_usd
                
                # Spread calculation (relative)
                def get_spread_pct(ticker):
                    bid, ask = ticker.get("bid", 0), ticker.get("ask", 0)
                    if not bid or not ask or ask <= bid:
                        return 0.005 # Default 50bps if data missing or locked
                    spread = ask - bid
                    mid = (ask + bid) / 2
                    return (spread / mid)

                g_spread = get_spread_pct(grvt_ticker)
                e_spread = get_spread_pct(ext_ticker)
                avg_spread_bps = ((g_spread + e_spread) / 2) * 10000
                
                # Ranking score: Higher OI and Lower Spread is better
                # Score = OI_Millions / Spread_BPS
                score = (total_oi_usd / 1_000_000) / max(avg_spread_bps, 0.5) 
                
                return {
                    "symbol": p["symbol"],
                    "grvt_oi": g_oi_usd,
                    "ext_oi": e_oi_usd,
                    "total_oi": total_oi_usd,
                    "price": (g_price + e_price) / 2 if g_price and e_price else (g_price or e_price),
                    "avg_spread_bps": avg_spread_bps,
                    "score": score,
                    "grvt_apy": grvt_apy,
                    "ext_apy": ext_apy
                }
            except Exception as e:
                logger.warning(f"Failed to fetch metrics for {p['symbol']}: {e}")
                return None

        # Execute all fetches in parallel
        oi_data = await asyncio.gather(*[fetch_metrics(p) for p in pairs])
        results = [r for r in oi_data if r is not None]
        
        # Sort by composite score descending
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:10]
