import asyncio
import logging
import signal
import sys
import os
import re
from contextlib import suppress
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


class SensitiveDataFilter(logging.Filter):
    PATTERNS = [
        (re.compile(r"(api_key['\"]?\s*[:=]\s*['\"]?)([^'\",}\s]+)", re.IGNORECASE), r"\1[REDACTED]"),
        (re.compile(r"(gravity=)([^;'\"]+)", re.IGNORECASE), r"\1[REDACTED]"),
        (re.compile(r"(gravity=')([^']+)(')", re.IGNORECASE), r"\1[REDACTED]\3"),
        (re.compile(r"(cookie_header=')([^']+)(')", re.IGNORECASE), r"\1[REDACTED]\3"),
        (re.compile(r"(grvt_cookie=<Morsel:\s*gravity=)([^;>\s]+)", re.IGNORECASE), r"\1[REDACTED]"),
        (re.compile(r"(return_value\.cookies=<SimpleCookie:\s*gravity=')([^']+)('>)", re.IGNORECASE), r"\1[REDACTED]\3"),
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
            redacted = rendered
            for pattern, replacement in self.PATTERNS:
                redacted = pattern.sub(replacement, redacted)
            if redacted != rendered:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


for handler in logging.getLogger().handlers:
    handler.addFilter(SensitiveDataFilter())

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
        self._shutdown_lock = asyncio.Lock()
        self._shutdown_complete = asyncio.Event()
        self._critical_tasks: dict[str, asyncio.Task] = {}
        self._fatal_error: Exception | None = None
        self._stopping = False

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

    async def _run_startup_step(self, label: str, operation, retries: int = 3, delay: int = 5):
        last_error = None
        for attempt in range(1, retries + 1):
            try:
                await operation()
                return
            except Exception as e:
                last_error = e
                logger.warning(f"{label} failed on startup (attempt {attempt}/{retries}): {e}")
                if attempt < retries:
                    await asyncio.sleep(delay)
        raise RuntimeError(f"{label} failed after {retries} attempts") from last_error

    def _spawn_critical_task(self, name: str, coro):
        task = asyncio.create_task(coro, name=f"dnaf:{name}")
        self._critical_tasks[name] = task
        task.add_done_callback(lambda done_task, task_name=name: self._handle_critical_task_done(task_name, done_task))
        return task

    def _handle_critical_task_done(self, name: str, task: asyncio.Task):
        self._critical_tasks.pop(name, None)

        if task.cancelled() or self._stopping:
            return

        try:
            exc = task.exception()
        except asyncio.CancelledError:
            return

        if exc is None:
            exc = RuntimeError(f"Critical task '{name}' exited unexpectedly")

        logger.critical(f"Critical task '{name}' failed: {exc}", exc_info=exc)
        if self._fatal_error is None:
            fatal_error = RuntimeError(f"Critical task '{name}' failed")
            fatal_error.__cause__ = exc
            self._fatal_error = fatal_error
        asyncio.create_task(self.stop())

    async def start(self):
        logger.info(f"🚀 DNAF Production Service ({self.env}) Initializing...")
        self.running = True
        self._shutdown_complete.clear()
        self._stopping = False
        self._fatal_error = None
        
        # Set log callbacks
        self.executor.set_logger(self.log_msg)
        self.risk.set_logger(self.log_msg)
        self.tg_bot.set_logger(self.log_msg)
        
        # 0. Initialize DB
        await self.db.init_db()
        
        # 1. Start Clients & Streams
        logger.info("📡 Starting Data API Streams...")
        await self._run_startup_step("Initial GRVT funding fetch", self.grvt.fetch_lite_funding_rates)
        
        # Price Stream
        initial_instruments = ["BTC_USDT_Perp", "ETH_USDT_Perp", "SOL_USDT_Perp"]
        await self._run_startup_step(
            "GRVT stream startup",
            lambda: self.grvt.stream_manager.start(initial_instruments),
        )
        
        # 2. Start supervised background loops
        self._spawn_critical_task("funding-poller", self.funding_polling_loop())
        self._spawn_critical_task("telegram-bot", self.tg_bot.start())
        self._spawn_critical_task("risk", self.risk.run_loops())
        self._spawn_critical_task("heartbeat", self.heartbeat_loop())
        
        logger.info("✅ DNAF Production Service Fully Active.")
        
        await self._shutdown_complete.wait()
        if self._fatal_error is not None:
            raise self._fatal_error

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
        async with self._shutdown_lock:
            if self._stopping:
                return

            self._stopping = True
            logger.info("🛑 Shutting down DNAF Service...")
            self.running = False
            self.tg_bot.is_running = False

            await self.risk.stop()
            for name, task in list(self._critical_tasks.items()):
                if task.done():
                    continue
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                self._critical_tasks.pop(name, None)

            cleanup_steps = [
                self.grvt.stream_manager.stop,
                self.grvt.close,
                self.ext.close,
            ]
            for cleanup in cleanup_steps:
                try:
                    await cleanup()
                except Exception as e:
                    logger.error(f"Shutdown cleanup error: {e}")
            self._shutdown_complete.set()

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
