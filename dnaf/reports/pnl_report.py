"""
PnL Report Generator

Generates a summary of realized PnL from closed farming trades.
Groups trades by date-asset, then shows platform breakdown inside each group.
"""
import logging
from datetime import datetime
from typing import Dict, Any, List
from collections import defaultdict
import csv
import io
from pysdk import grvt_raw_types as types

logger = logging.getLogger(__name__)

class PnLReportGenerator:
    def __init__(self, grvt, ext, db):
        self.grvt = grvt
        self.ext = ext
        self.db = db
        # No carryover needed - we calculate from actual deposits and current balances
        # True All-Time PnL = Current Equity - Total Deposits - Starting Balance
        # Starting: EXT $170.08, GRVT $0
        # Deposits: EXT $900, GRVT $1,201.20 ($100.06 + $1,101.14)
        # Current: EXT $820.51, GRVT $1,450.19
        # True PnL = $2,270.70 - $2,101.20 - $170.08 = -$0.58
        self.CARRYOVER_PNL = 0.0 
    
    async def generate_report(self, since_date: str = "2026-01-14") -> Dict[str, Any]:
        """
        Generates a PnL report for closed trades since the given date.
        Fetches realized PnL from both GRVT and EXT APIs.
        """
        try:
            since_ts = int(datetime.strptime(since_date, "%Y-%m-%d").timestamp() * 1000)
            
            # 1. Fetch from both exchanges
            ext_positions = await self._fetch_ext_positions_history(since_ts)
            grvt_fills = await self._fetch_grvt_fill_history(since_ts)
            
            # 2. Fetch Funding (GRVT)
            grvt_funding = await self._calculate_grvt_funding(since_ts)
            
            # Combine all trading data
            all_data = ext_positions + grvt_fills
            
            if not all_data:
                return {"groups": [], "grand_total": 0.0, "message": "No closed positions found."}
            
            # Group by date-asset
            groups = self._group_by_date_asset(all_data)
            
            # Calculate totals
            total_price_pnl = sum(g['net_pnl'] for g in groups)
            grand_total_vol = sum(g['total_vol'] for g in groups)
            
            # Grand Total = Trading PnL + Funding PnL
            # grvt_funding is already ( -amount ) sum
            grand_total = total_price_pnl + grvt_funding
            
            return {
                "groups": groups,
                "grand_total": grand_total,
                "grand_total_vol": grand_total_vol,
                "grvt_funding": grvt_funding,
                "carryover": self.CARRYOVER_PNL,
                "price_pnl": total_price_pnl
            }
            
        except Exception as e:
            logger.error(f"PnL Report generation failed: {e}")
            import traceback
            traceback.print_exc()
            return {"groups": [], "grand_total": 0.0, "error": str(e)}
    
    async def _calculate_grvt_funding(self, since_ts: int) -> float:
        """
        Fetches and sums all GRVT funding payments since given timestamp.
        Uses -amount logic (Negative = Profit).
        """
        total_fund = 0.0
        since_ns = str(since_ts * 1000000)
        try:
            path = self.grvt.raw_client.td_rpc + "/full/v1/funding_payment_history"
            body = {
                "sub_account_id": self.grvt.auth.account_id,
                "limit": 1000,
                "start_time": since_ns
            }
            resp = await self.grvt.raw_client._post(True, path, body)
            result = resp.get("result", [])
            for item in result:
                # Sign fix: Negative amount = we GET paid = profit.
                # So PnL += (-amount)
                total_fund -= float(item.get("amount", 0) or 0)
            return total_fund
        except Exception as e:
            logger.error(f"Failed to fetch GRVT funding history: {e}")
            return 0.0

    async def _fetch_ext_positions_history(self, since_ts: int) -> List[Dict[str, Any]]:
        """
        Fetches EXT closed positions with pagination using cursors.
        """
        positions = []
        cursor = None
        try:
            while True:
                resp = await self.ext.sdk_client.account.get_positions_history(limit=100, cursor=cursor)
                if not resp.data:
                    break
                
                for p in resp.data:
                    closed_time = int(getattr(p, 'closed_time', 0) or 0)
                    if not closed_time or closed_time < since_ts:
                        continue
                    
                    ts_closed = datetime.fromtimestamp(closed_time / 1000)
                    realised_pnl = float(getattr(p, 'realised_pnl', 0) or 0)
                    # EXT Position breakdown includes funding
                    breakdown = getattr(p, 'realised_pnl_breakdown', {})
                    # If it's a model (X10 SDK often uses models), try to access funding_fees
                    if hasattr(breakdown, 'funding_fees'):
                        pos_funding = float(breakdown.funding_fees or 0)
                    elif isinstance(breakdown, dict):
                        pos_funding = float(breakdown.get('funding_fees', 0) or 0)
                    else:
                        pos_funding = 0.0

                    size = float(getattr(p, 'size', 0) or 0)
                    price = float(getattr(p, 'open_price', 0) or 0)
                    exit_price = float(getattr(p, 'exit_price', 0) or 0)
                    
                    # Volume = Entry + Exit
                    volume = (size * price) + (size * exit_price)
                    
                    market = getattr(p, 'market', '')
                    asset = market.split('-')[0] if '-' in market else market
                    
                    positions.append({
                        "id": str(getattr(p, 'id', '')),
                        "asset": asset,
                        "platform": "EXT",
                        "pnl": realised_pnl,
                        "volume": volume,
                        "price": price,
                        "date": ts_closed.strftime("%Y-%m-%d"),
                        "timestamp": closed_time
                    })
                
                if len(resp.data) < 100:
                    break
                    
                # SDK uses cursor or next_cursor
                if hasattr(resp, 'cursor') and resp.cursor:
                    cursor = resp.cursor
                elif hasattr(resp, 'next_cursor') and resp.next_cursor:
                    cursor = resp.next_cursor
                else:
                    break
                    
            return positions
        except Exception as e:
            logger.error(f"Failed to fetch EXT positions history: {e}")
            return []
    
    async def _fetch_grvt_fill_history(self, since_ts: int) -> List[Dict[str, Any]]:
        """
        Fetches GRVT fill history using end_time pagination to go backwards through history.
        This ensures we capture ALL historical fills, not just recent ones.
        """
        fills = []
        seen_ids = set()
        since_ns = str(since_ts * 1000000)
        
        try:
            from datetime import datetime, timezone, timedelta
            
            # Start from now and work backwards
            current_end = datetime.now(timezone.utc)
            
            while True:
                end_ns = str(int(current_end.timestamp() * 1000) * 1000000)
                
                # Use direct HTTP POST to the fill_history endpoint
                path = self.grvt.raw_client.td_rpc + "/full/v1/fill_history"
                body = {
                    "sub_account_id": self.grvt.auth.account_id,
                    "limit": 1000,
                    "end_time": end_ns,
                }
                
                resp = await self.grvt.raw_client._post(True, path, body)
                result = resp.get("result", [])
                
                if not result:
                    break
                
                new_count = 0
                for f in result:
                    if f["trade_id"] not in seen_ids:
                        seen_ids.add(f["trade_id"])
                        fills.append(f)
                        new_count += 1
                
                # Get the oldest fill's timestamp
                oldest_ns = int(result[-1]["event_time"])
                oldest_dt = datetime.fromtimestamp(oldest_ns / 1e9, tz=timezone.utc)
                
                # Stop if we've gone past the since date
                if oldest_dt.timestamp() * 1e9 < int(since_ns):
                    break
                
                # Move the end time back
                current_end = oldest_dt - timedelta(seconds=1)
                
                # Safety check
                if new_count == 0:
                    break

            # Process standardized format
            standardized = []
            for f in fills:
                # GRVT Sign Conventions (from SESSION_SUMMARY.md):
                # - Realized PnL: positive = profit, negative = loss (standard)
                # - Funding: negative = profit (being paid), positive = cost (paying)
                # - Fees: negative = profit (maker rebate), positive = cost (taker)
                # Net PnL = Realized - Funding - Fees
                rpnl = float(f.get('realized_pnl', 0) or 0)
                fee = float(f.get('fee', 0) or 0)
                # Note: funding is handled separately in generate_report()
                net_pnl = rpnl - fee
                
                event_time_ms = int(f.get('event_time', 0)) // 1000000
                ts = datetime.fromtimestamp(event_time_ms / 1000)
                
                size = float(f.get('size', 0) or 0)
                price = float(f.get('price', 0) or 0)
                volume = size * price
                
                instrument = f.get('instrument', '')
                asset = instrument.split('_')[0] if '_' in instrument else instrument
                
                standardized.append({
                    "id": f.get('trade_id'),
                    "asset": asset,
                    "platform": "GRVT",
                    "pnl": net_pnl,
                    "volume": volume,
                    "price": price,
                    "date": ts.strftime("%Y-%m-%d"),
                    "timestamp": event_time_ms
                })
            return standardized
        except Exception as e:
            logger.error(f"Failed to fetch GRVT fill history: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def _group_by_date_asset(self, data: List[Dict]) -> List[Dict]:
        """
        Groups positions by date-asset combination.
        Returns list of groups with platform breakdown.
        """
        if not data:
            return []
        
        # Group by date + asset - track both PnL and volume
        date_asset_pnl = defaultdict(lambda: defaultdict(float))
        date_asset_vol = defaultdict(lambda: defaultdict(float))
        
        for item in data:
            key = (item.get('date', ''), item.get('asset', ''))
            platform = item.get('platform', '')
            date_asset_pnl[key][platform] += item.get('pnl', 0)
            date_asset_vol[key][platform] += item.get('volume', 0)
        
        groups = []
        # Sort descending by date so most recent are first
        sorted_keys = sorted(date_asset_pnl.keys(), reverse=True)
        for key in sorted_keys:
            date, asset = key
            platform_pnl = date_asset_pnl[key]
            platform_vol = date_asset_vol[key]
            net_pnl = sum(platform_pnl.values())
            total_vol = sum(platform_vol.values())
            
            groups.append({
                "date": date,
                "asset": asset,
                "platforms": dict(platform_pnl),
                "volumes": dict(platform_vol),
                "net_pnl": net_pnl,
                "total_vol": total_vol
            })
        
        return groups
    
    def format_telegram(self, report: Dict[str, Any]) -> str:
        """
        Formats the report for Telegram display as a compact table.
        """
        if report.get('error'):
            return f"❌ Report Error: {report['error']}"
        
        if not report.get('groups'):
            return "📊 **Farming PnL Report**\n\n_No closed trades found since Jan 14._"
        
        lines = ["📊 **PnL Report (All-Time)**"]
        # Add summary to the top
        total = report['grand_total']
        total_vol = report.get('grand_total_vol', 0)
        
        lines.append(f"💰 **Trading PnL: `${total:+,.2f}`**")
        lines.append(f"📈 Total Volume: `${total_vol:,.0f}`")
        lines.append("")
        lines.append("```")
        lines.append("Date   Asset  Vol    GRVT   EXT    Net")
        lines.append("-" * 42)
        
        for g in report['groups']:
            date = g['date'][5:]  # MM-DD
            asset = g['asset'][:5]  # Truncate
            
            vol = g['total_vol']
            grvt = g['platforms'].get('GRVT', 0)
            ext = g['platforms'].get('EXT', 0)
            net = g['net_pnl']
            
            # Use 1-decimal precision for compact table
            vol_str = f"{vol/1000:>3.0f}k" if vol >= 1000 else f"{vol:>4.0f}"
            g_str = f"{grvt:+.1f}" if grvt else "-"
            e_str = f"{ext:+.1f}" if ext else "-"
            n_str = f"{net:+.1f}"
            
            lines.append(f"{date:<6} {asset:<5} {vol_str:<6} {g_str:>5} {e_str:>5} {n_str:>6}")
        
        lines.append("-" * 42)
        vol_total_str = f"{total_vol/1000:>5.1f}k" if total_vol >= 1000 else f"{total_vol:>6.0f}"
        lines.append(f"TOTAL{' '*7}{vol_total_str}{' '*11}{total:+.2f}")
        lines.append("```")
        
        emoji = "🟢" if total >= 0 else "🔴"
        lines.append(f"**Status:** {emoji}")
        
        return "\n".join(lines)

    async def generate_csv(self, since_date: str = "2026-01-14") -> str:
        """
        Generates a CSV string of all individual trades.
        """
        since_ts = int(datetime.strptime(since_date, "%Y-%m-%d").timestamp() * 1000)
        
        ext_positions = await self._fetch_ext_positions_history(since_ts)
        grvt_fills = await self._fetch_grvt_fill_history(since_ts)
        
        all_trades = ext_positions + grvt_fills
        all_trades.sort(key=lambda x: x['timestamp'])
        
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=["timestamp", "date", "platform", "asset", "id", "price", "pnl", "volume"])
        writer.writeheader()
        
        for t in all_trades:
            # Human readable timestamp
            t_readable = datetime.fromtimestamp(t['timestamp'] / 1000).strftime("%Y-%m-%d %H:%M:%S")
            writer.writerow({
                "timestamp": t_readable,
                "date": t['date'],
                "platform": t['platform'],
                "asset": t['asset'],
                "id": t['id'],
                "price": f"{t['price']:.6f}",
                "pnl": f"{t['pnl']:.4f}",
                "volume": f"{t['volume']:.2f}"
            })
            
        return output.getvalue()


