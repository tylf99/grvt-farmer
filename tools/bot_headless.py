import asyncio
import logging
from datetime import datetime
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.strategy.optimizer import MarketOptimizer
from dnaf.storage.db import TradeLogger
from dnaf.strategy.delta_neutral import DeltaNeutralStrategy
from dnaf.alerts.telegram import TelegramAlerts

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("DNAF_Bot")

class DNAFBot:
    def __init__(self):
        self.grvt_auth = GRVTAuth()
        self.grvt_client = GRVTClient(self.grvt_auth)
        self.ext_auth = ExtendedAuth()
        self.ext_client = ExtendedClient(self.ext_auth)
        self.db = TradeLogger()
        self.alerts = TelegramAlerts()
        self.optimizer = MarketOptimizer(self.grvt_client, self.ext_client)
        self.strategy = DeltaNeutralStrategy(self.grvt_client, self.ext_client, self.db)

    async def run_sentinel_loop(self):
        """
        Main background loop for DNAF logic.
        """
        await self.db.init_db()
        logger.info("🤖 DNAF Sentinel Started...")
        await self.alerts.send_message("🤖 *DNAF Sentinel Online*\nMonitoring liquidity and funding...")

        while True:
            try:
                # 1. Check Rebalance / Equity Drift
                summary = await self.grvt_client.get_account_summary()
                ext_bal = await self.ext_client.get_balances()
                
                grvt_equity = float(summary.get("total_equity", 0))
                ext_equity = float(ext_bal.get("total_equity", 0))
                
                is_imb, imb_msg = self.optimizer.check_rebalance(grvt_equity, ext_equity)
                if is_imb:
                    logger.warning(imb_msg)
                    await self.alerts.send_message(imb_msg)

                # 2. Check Open Positions for OI Maximizer
                trades = await self.db.get_trades(limit=10)
                # Note: In production you'd track active positions specifically
                for t in trades:
                    if t['status'] == 'FILLED':
                        # Example: opened_at = t['timestamp'] 
                        # logic to check if should_close_position
                        pass
                
                # 3. Analyze Market for Alerts
                best_pairs = await self.optimizer.get_best_farming_pairs()
                for p in best_pairs:
                    if not p['is_safe']:
                        logger.warning(f"High funding cost for {p['symbol']}: {p['net_cost']}%")

                await asyncio.sleep(600) # Check every 10 minutes
            except Exception as e:
                logger.error(f"Sentinel Loop Error: {e}")
                await asyncio.sleep(60)

if __name__ == "__main__":
    bot = DNAFBot()
    asyncio.run(bot.run_sentinel_loop())
