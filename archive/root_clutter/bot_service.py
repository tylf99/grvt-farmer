import asyncio
import logging
import signal
import sys
import os
from datetime import datetime

# Set PYTHONPATH to project root to ensure imports work correctly
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Import here to ensure they aren't initialized before the loop in some weird way
# (Though usually imports are fine, some SDKs have side effects)

# Logging to stdout for systemd/journalctl
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(name)s: %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("DNAF_Service")

class DNAFService:
    def __init__(self, env: str = "mainnet"):
        from dnaf.auth.grvt import GRVTAuth
        from dnaf.connectors.grvt_client import GRVTClient
        from dnaf.auth.extended import ExtendedAuth
        from dnaf.connectors.extended_client import ExtendedClient
        from dnaf.storage.db import TradeLogger
        from dnaf.alerts.telegram import TelegramAlerts
        from dnaf.alerts.telegram_bot import TelegramBot
        from dnaf.core.execution import ExecutionManager
        from dnaf.monitor.risk import RiskConsolidator

        self.env = env
        self.grvt_auth = GRVTAuth(env=env)
        self.ext_auth = ExtendedAuth(env=env)
        
        self.grvt = GRVTClient(self.grvt_auth)
        self.ext = ExtendedClient(self.ext_auth)
        self.db = TradeLogger()
        self.telegram = TelegramAlerts()
        
        self.executor = ExecutionManager(self.grvt, self.ext, self.db, self.telegram)
        self.risk = RiskConsolidator(self.grvt, self.ext, self.db, self.telegram)
        
        # Bridge managers
        self.executor.set_risk_manager(self.risk)
        
        # Telegram Bot (Operator)
        self.tg_bot = TelegramBot(self.executor, self.risk)
        
        self.running = False

    def log_msg(self, msg: str):
        # Mirror DNAFTerminal.log_msg for manager callbacks
        timestamp = datetime.now().strftime('%H:%M:%S')
        log_line = f"[{timestamp}] {msg}"
        logger.info(msg)
        try:
            with open("/tmp/dnaf_service.log", "a") as f:
                f.write(log_line + "\n")
        except:
            pass

    async def start(self):
        logger.info(f"🚀 DNAF Production Service ({self.env}) Initializing...")
        self.running = True
        
        # Set log callbacks
        self.executor.set_logger(self.log_msg)
        self.risk.set_logger(self.log_msg)
        self.tg_bot.set_logger(self.log_msg)
        
        # 0. Initialize DB
        await self.db.init_db()
        
        # 1. Start Clients & Streams
        logger.info("📡 Starting Data API Streams...")
        await self.grvt.fetch_lite_funding_rates()
        asyncio.create_task(self.funding_polling_loop())
        
        # Price Stream
        initial_instruments = ["BTC_USDT_Perp", "ETH_USDT_Perp", "SOL_USDT_Perp"]
        await self.grvt.stream_manager.start(initial_instruments)
        
        # 2. Start Telegram Bot
        asyncio.create_task(self.tg_bot.start())
        
        # 3. Start Risk Consolidator Loops
        asyncio.create_task(self.risk.run_loops())
        
        # 4. Start Heartbeat Loop
        asyncio.create_task(self.heartbeat_loop())
        
        logger.info("✅ DNAF Production Service Fully Active.")
        
        # Keep alive
        while self.running:
            await asyncio.sleep(1)

    async def heartbeat_loop(self):
        """Updates a heartbeat file every 30 seconds for external watchdog monitoring."""
        heartbeat_file = "/tmp/dnaf_bot_heartbeat"
        while self.running:
            try:
                with open(heartbeat_file, "w") as f:
                    f.write(datetime.now().isoformat())
                await asyncio.sleep(30)
            except Exception as e:
                logger.error(f"Heartbeat Error: {e}")
                await asyncio.sleep(5)

    async def funding_polling_loop(self):
        while self.running:
            try:
                await self.grvt.fetch_lite_funding_rates()
                await asyncio.sleep(10)
            except Exception as e:
                logger.error(f"Funding Poller Error: {e}")
                await asyncio.sleep(30)

    async def stop(self):
        logger.info("🛑 Shutting down DNAF Service...")
        self.running = False

if __name__ == "__main__":
    async def main():
        env = os.getenv("DNAF_ENV", "mainnet")
        service = DNAFService(env=env)
        
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(sig, lambda: asyncio.create_task(service.stop()))
            
        await service.start()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as e:
        logger.critical(f"UNHANDLED EXIT: {e}")
        sys.exit(1)
