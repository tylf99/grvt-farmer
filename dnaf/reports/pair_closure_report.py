"""
Cross-DEX Trade Pair Closure Reporter

Detects when hedged positions close across GRVT and EXT, then generates
detailed reports showing the combined net PnL including funding and fees.
"""
import logging
from typing import Dict, List, Optional, Any
from datetime import datetime, timedelta
from collections import defaultdict

logger = logging.getLogger(__name__)

class PairClosureReporter:
    def __init__(self, grvt_client, ext_client):
        self.grvt = grvt_client
        self.ext = ext_client
        self.last_check_time = None
        
    async def detect_recent_closures(self, lookback_minutes: int = 60) -> List[Dict[str, Any]]:
        """
        Detects EXT positions that closed recently and matches them with GRVT fills.
        
        Returns:
            List of dicts with 'ext' and 'grvt' keys containing position data
        """
        try:
            # Calculate lookback timestamp
            lookback_ts = int((datetime.now() - timedelta(minutes=lookback_minutes)).timestamp() * 1000)
            
            # Fetch recent EXT closures
            ext_closures = []
            resp = await self.ext.sdk_client.account.get_positions_history(limit=50)
            
            if not resp.data:
                return []
            
            for p in resp.data:
                closed_time = int(getattr(p, 'closed_time', 0) or 0)
                if closed_time >= lookback_ts:
                    ext_closures.append(p)
            
            # Match each EXT closure with GRVT fills
            pairs = []
            for ext_pos in ext_closures:
                asset = getattr(ext_pos, 'market', '').split('-')[0]  # BERA-USD -> BERA
                open_ts = int(getattr(ext_pos, 'created_time', 0))
                close_ts = int(getattr(ext_pos, 'closed_time', 0))
                
                grvt_synthetic = await self.match_grvt_fills(asset, open_ts, close_ts)
                
                if grvt_synthetic:
                    pairs.append({
                        'ext': ext_pos,
                        'grvt': grvt_synthetic,
                        'asset': asset
                    })
            
            return pairs
            
        except Exception as e:
            logger.error(f"Error detecting closures: {e}")
            return []
    
    async def match_grvt_fills(self, asset: str, ext_open_ts: int, ext_close_ts: int) -> Optional[Dict[str, Any]]:
        """
        Searches GRVT fill history for matching asset fills within the time window.
        Aggregates them into a synthetic position.
        
        Args:
            asset: Asset symbol (e.g., 'BERA')
            ext_open_ts: EXT position open timestamp (ms)
            ext_close_ts: EXT position close timestamp (ms)
            
        Returns:
            Dict with aggregated GRVT position data or None if no matches
        """
        try:
            # Expand window by ±5 minutes for clock skew
            window_start = ext_open_ts - (5 * 60 * 1000)
            window_end = ext_close_ts + (5 * 60 * 1000)
            
            # Fetch GRVT fills
            path = self.grvt.raw_client.td_rpc + "/full/v1/fill_history"
            body = {"sub_account_id": self.grvt.auth.account_id, "limit": 500}
            resp = await self.grvt.raw_client._post(True, path, body)
            
            if "result" not in resp:
                return None
            
            # Filter and aggregate fills
            matching_fills = []
            for f in resp["result"]:
                instrument = f.get("instrument", "")
                if asset not in instrument:
                    continue
                
                ts = int(f.get("event_time", 0)) // 1000000
                if window_start <= ts <= window_end:
                    matching_fills.append(f)
            
            if not matching_fills:
                return None
            
            # Aggregate fills into synthetic position
            total_realized_pnl = 0.0
            total_fees = 0.0
            total_size = 0.0
            
            for f in matching_fills:
                total_realized_pnl += float(f.get("realized_pnl", 0) or 0)
                total_fees += float(f.get("fee", 0) or 0)
                total_size += abs(float(f.get("size", 0) or 0))
            
            # Fetch funding for this position's lifetime
            funding = await self.fetch_grvt_funding_for_position(asset, ext_open_ts, ext_close_ts)
            
            return {
                'asset': asset,
                'realized_pnl': total_realized_pnl,
                'fees': total_fees,
                'funding': funding,
                'size': total_size,
                'open_time': ext_open_ts,
                'close_time': ext_close_ts,
                'fill_count': len(matching_fills)
            }
            
        except Exception as e:
            logger.error(f"Error matching GRVT fills for {asset}: {e}")
            return None
    
    async def fetch_grvt_funding_for_position(self, asset: str, open_ts: int, close_ts: int) -> float:
        """
        Fetches GRVT funding payments for an asset within a specific time window.
        
        Args:
            asset: Asset symbol
            open_ts: Position open timestamp (ms)
            close_ts: Position close timestamp (ms)
            
        Returns:
            Total funding amount (negative = paid, positive = received)
        """
        try:
            # Convert to nanoseconds for GRVT API
            start_ns = str(open_ts * 1000000)
            
            path = self.grvt.raw_client.td_rpc + "/full/v1/funding_payment_history"
            body = {
                "sub_account_id": self.grvt.auth.account_id,
                "start_time": start_ns,
                "limit": 1000
            }
            resp = await self.grvt.raw_client._post(True, path, body)
            
            if "result" not in resp:
                return 0.0
            
            total_funding = 0.0
            for item in resp["result"]:
                instrument = item.get("instrument", "")
                if asset not in instrument:
                    continue
                
                ts = int(item.get("event_time", 0)) // 1000000
                if open_ts <= ts <= close_ts:
                    # Subtract amount (negative = credit for longs)
                    total_funding -= float(item.get("amount", 0) or 0)
            
            return total_funding
            
        except Exception as e:
            logger.error(f"Error fetching GRVT funding for {asset}: {e}")
            return 0.0
    
    async def generate_pair_report(self, ext_position, grvt_synthetic: Dict, asset: str) -> str:
        """
        Generates a formatted Telegram message for a closed trade pair.
        
        Args:
            ext_position: EXT position object
            grvt_synthetic: Aggregated GRVT position dict
            asset: Asset symbol
            
        Returns:
            Formatted report string
        """
        try:
            # Extract EXT details
            ext_side = getattr(ext_position, 'side', 'UNKNOWN')
            ext_bd = getattr(ext_position, 'realised_pnl_breakdown', None)
            
            ext_price_pnl = float(getattr(ext_bd, 'trade_pnl', 0) or 0)
            ext_funding = float(getattr(ext_bd, 'funding_fees', 0) or 0)
            ext_fees = float(getattr(ext_bd, 'open_fees', 0) or 0) + float(getattr(ext_bd, 'close_fees', 0) or 0)
            ext_net = float(getattr(ext_position, 'realised_pnl', 0) or 0)
            
            # Extract GRVT details
            grvt_price_pnl = grvt_synthetic['realized_pnl']
            grvt_funding = grvt_synthetic['funding']
            grvt_fees = grvt_synthetic['fees']
            grvt_net = grvt_price_pnl - grvt_fees + grvt_funding
            
            # Infer GRVT side (opposite of EXT for hedge)
            grvt_side = "LONG" if ext_side == "SHORT" else "SHORT"
            
            # Calculate combined
            combined_price = ext_price_pnl + grvt_price_pnl
            combined_funding = ext_funding + grvt_funding
            combined_fees = ext_fees + grvt_fees
            combined_net = ext_net + grvt_net
            
            # Format report
            report = f"""🎯 TRADE PAIR CLOSED: {asset}

[EXT] {ext_side}
  💰 Price PnL:   ${ext_price_pnl:+.2f}
  ⚓ Funding:     ${ext_funding:+.2f}
  ⛽ Fees:        ${ext_fees:+.2f}
  🏁 NET:         ${ext_net:+.2f}

[GRVT] {grvt_side} ({grvt_synthetic['fill_count']} fills)
  💰 Price PnL:   ${grvt_price_pnl:+.2f}
  ⚓ Funding:     ${grvt_funding:+.2f}
  ⛽ Fees:        ${grvt_fees:+.2f}
  🏁 NET:         ${grvt_net:+.2f}

━━━━━━━━━━━━━━━━━━━━
🌎 COMBINED NET: ${combined_net:+.2f}

📊 Breakdown:
  Price Hedge:  ${combined_price:+.2f}
  Net Funding:  ${combined_funding:+.2f}
  Total Fees:   ${combined_fees:+.2f}
"""
            
            return report
            
        except Exception as e:
            logger.error(f"Error generating pair report: {e}")
            return f"❌ Error generating report for {asset}: {str(e)}"
