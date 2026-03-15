import asyncio
import logging
from typing import Dict, Any, List
from decimal import Decimal
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient

logger = logging.getLogger(__name__)

class ShadowMonitor:
    """
    Independent monitor that verifies the 'True State' of the exchanges.
    Bypasses the bot's internal tracking variables.
    """
    def __init__(self, grvt_client: GRVTClient, ext_client: ExtendedClient):
        self.grvt = grvt_client
        self.ext = ext_client
        self.last_audit_data = {}
        self.log_callback = None

    def set_logger(self, callback):
        self.log_callback = callback

    def _log(self, msg: str):
        if self.log_callback:
            self.log_callback(msg)
        logger.info(msg)

    async def audit_delta_neutrality(self) -> Dict[str, Any]:
        """
        Queries both exchanges for current positions and verifies balance.
        """
        results = {
            "status": "HEALTHY",
            "delta_imbalance": Decimal("0"),
            "total_equity": Decimal("0"),
            "total_upl": Decimal("0"),       # Unrealized Only
            "total_realized": Decimal("0"),  # Fees/Funding Sum
            "positions": {},
            "errors": []
        }

        try:
            # 0. Fetch Balances/Equity & Positions Parallelized
            async def fetch_grvt_data():
                summary = await self.grvt.get_account_summary()
                positions = await self.grvt.get_positions()
                return summary, positions

            async def fetch_ext_data():
                balances = await self.ext.get_balances()
                positions = await self.ext.get_positions()
                return balances, positions

            results_list = await asyncio.gather(
                fetch_grvt_data(),
                fetch_ext_data(),
                return_exceptions=True
            )
            
            # Unpack GRVT
            g_res = results_list[0]
            if isinstance(g_res, Exception):
                results["errors"].append(f"GRVT Audit Error: {g_res}")
                g_summary, grvt_raw = {}, []
            else:
                g_summary, grvt_raw = g_res
                results["total_equity"] += Decimal(str(g_summary.get("total_equity") or 0))
            
            # Unpack EXT
            e_res = results_list[1]
            if isinstance(e_res, Exception):
                results["errors"].append(f"EXT Audit Error: {e_res}")
                e_bal, e_raw_pos_resp = {}, {"positions": []}
            else:
                e_bal, e_raw_pos_resp = e_res
                results["total_equity"] += Decimal(str(e_bal.get("total_equity") or 0))
            
            ext_raw = e_raw_pos_resp.get("positions", []) if isinstance(e_raw_pos_resp, dict) else []

            if results["errors"]:
                results["status"] = "ERROR"
                self.last_audit_data = results
                logger.error(f"Shadow audit aborted due to exchange fetch errors: {results['errors']}")
                return results

            # 1. Process GRVT Positions
            grvt_pos = {}
            for p in grvt_raw:
                raw_instrument = p.get('instrument')
                if not raw_instrument:
                    inst_info = p.get('instrument_info', {})
                    if hasattr(inst_info, 'base_asset_symbol'):
                         raw_instrument = inst_info.base_asset_symbol
                    elif isinstance(inst_info, dict):
                         raw_instrument = inst_info.get('base_asset_symbol')
                
                if not raw_instrument:
                    symbol = "UNKNOWN"
                else:
                    symbol = raw_instrument.split('_')[0] + "-USD" if "_" in raw_instrument else raw_instrument
                
                size = Decimal(str(p.get('size') or 0))
                
                # Standarize variable extraction
                unrealized = Decimal(str(p.get('unrealized_pnl') or 0))
                
                # Fix: GRVT realized_pnl excludes funding, so we must add cumulative funding/fees.
                realized_raw = Decimal(str(p.get('realized_pnl') or 0))
                cum_funding = Decimal(str(p.get('cumulative_realized_funding_payment') or 0))
                cum_fees = Decimal(str(p.get('cumulative_fee') or 0))
                # Rebates are positive in our system, so invert the GRVT charges
                realized = realized_raw - (cum_funding + cum_fees)
                
                pnl = unrealized + realized
                
                grvt_pos[symbol] = {
                    "size": size,
                    "unrealized": unrealized,
                    "realized": realized,
                    "mark": float(p.get('mark_price') or 0),
                    "entry": float(p.get('entry_price') or 0)
                }
                results["total_upl"] += unrealized
                results["total_realized"] += realized

            ext_pos = {}
            for p in ext_raw:
                mkt = p.get('market', '')
                symbol = mkt.split('-')[0] + "-USD" if '-' in mkt else mkt
                size = Decimal(str(p.get('size') or 0))
                # Include unrealized and realized (EXT realised includes fees)
                unrealized = Decimal(str(p.get('unrealised_pnl') or 0))
                realized = Decimal(str(p.get('realised_pnl') or 0))
                pnl = unrealized + realized
                
                side = p.get('side', 'LONG').upper()
                if side == 'SHORT' or side == 'SELL':
                    size = -size
                
                ext_pos[symbol] = {
                    "size": size,
                    "unrealized": unrealized,
                    "realized": realized,
                    "mark": float(p.get('mark_price') or 0),
                    "entry": float(p.get('open_price') or 0)
                }
                results["total_upl"] += unrealized
                results["total_realized"] += realized

            # 3. Reconcile
            all_symbols = set(grvt_pos.keys()) | set(ext_pos.keys())
            for sym in all_symbols:
                g_data = grvt_pos.get(sym, {"size": Decimal("0"), "pnl": Decimal("0")})
                e_data = ext_pos.get(sym, {"size": Decimal("0"), "pnl": Decimal("0")})
                
                net = g_data["size"] + e_data["size"]
                
                results["positions"][sym] = {
                    "grvt": g_data["size"],
                    "ext": e_data["size"],
                    "net_delta": net
                }

                if abs(net) > Decimal("0.0001"):
                    results["status"] = "DESYNC"
                    results["delta_imbalance"] += abs(net)

        except Exception as e:
            results["status"] = "ERROR"
            results["errors"].append(str(e))
            logger.error(f"Shadow Audit Failed: {e}")

        self.last_audit_data = results
        return results

    async def get_all_positions(self) -> List[Dict[str, Any]]:
        """
        Fetches fresh detailed position data including fees.
        """
        positions = []
        try:
            # Parallelize initial data gathering
            async def get_grvt_positions_and_funding():
                await self.grvt.fetch_lite_funding_rates()
                return await self.grvt.get_positions()

            grvt_task = get_grvt_positions_and_funding()
            ext_task = self.ext.get_positions()

            grvt_raw, ext_raw_resp = await asyncio.gather(grvt_task, ext_task)
            
            # GRVT
            for p in grvt_raw:
                raw_instrument = p.get('instrument', 'UNKNOWN')
                asset = raw_instrument.split('_')[0] if '_' in raw_instrument else raw_instrument
                size = float(p.get('size') or 0)
                if abs(size) > 0:
                    unrealized = float(p.get('unrealized_pnl') or 0)
                    realized = float(p.get('realized_pnl') or 0)
                    total_pnl = unrealized + realized
                    
                    # Combined Fees: Trading Fees (cumulative) + Cumulative Funding
                    cum_funding = float(p.get('cumulative_realized_funding_payment') or 0)
                    cum_fees = float(p.get('cumulative_fee') or 0)
                    # Use the same logic as cli_terminal for displaying rebates as positive
                    fees_display = -(cum_funding + cum_fees)
                    
                    # Get funding rate
                    fr_data = await self.grvt.get_funding_rate(raw_instrument)
                    rate = fr_data.get('rate', 0.0) if fr_data else 0.0
                    interval = fr_data.get('interval', 8) if fr_data else 8

                    positions.append({
                        "asset": asset,
                        "dex": "GRVT",
                        "size": abs(size),
                        "pnl": total_pnl,
                        "unrealized_pnl": unrealized,
                        "fees": fees_display, 
                        "funding_rate": rate,
                        "funding_interval": interval,
                        "side": "LONG" if size > 0 else "SHORT",
                        "mark": float(p.get('mark_price') or 0)
                    })
            
            # EXT
            ext_raw = ext_raw_resp.get("positions", [])
            
            # Pre-fetch EXT markets once to satisfy ensure_markets cache
            await self.ext._ensure_markets()
            
            for p in ext_raw:
                asset = p.get('market', '').split('-')[0]
                size = float(p.get('size') or 0)
                if abs(size) > 0:
                    side_raw = str(p.get('side', 'BUY')).upper()
                    side = "LONG" if (side_raw == "BUY" or side_raw == "LONG") else "SHORT"
                    
                    # Calculate total PnL (EXT realised_pnl includes fees)
                    unrealized = float(p.get('unrealised_pnl') or 0)
                    realized = float(p.get('realised_pnl') or 0)
                    total_pnl = unrealized + realized
                    
                    # Get funding rate (hourly) - uses cache now
                    rate = await self.ext.get_funding_rate(p.get('market', ''))
                    
                    positions.append({
                        "asset": asset,
                        "dex": "EXT",
                        "size": abs(size),
                        "pnl": total_pnl,
                        "unrealized_pnl": unrealized,
                        "fees": realized,  # EXT realised includes fees
                        "funding_rate": float(rate),
                        "funding_interval": 1, # EXT is always 1h
                        "side": side,
                        "mark": float(p.get('mark_price') or 0)
                    })
        except Exception as e:
            logger.error(f"Failed to fetch positions for Telegram: {e}")
        
        return positions

    async def run_loop(self, interval: int = 10):
        """
        Background loop for continuous auditing.
        """
        while True:
            audit = await self.audit_delta_neutrality()
            if audit["status"] == "DESYNC":
                logger.warning(f"⚠️ SHADOW MONITOR DETECTED DESYNC: {audit['positions']}")
            await asyncio.sleep(interval)
