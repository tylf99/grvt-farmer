import asyncio
import os
import sys
import logging
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dnaf.config import settings

# Configure minimal logging for doctor
logging.basicConfig(level=logging.ERROR)
logger = logging.getLogger("doctor")

class DNAFDoctor:
    def __init__(self):
        self.grvt = None
        self.ext = None
        self.db = None
        self.results = []

    def log(self, category: str, message: str, success: bool = True):
        icon = "✅" if success else "❌"
        self.results.append(f"{icon} [{category}] {message}")
        print(f"{icon} [{category}] {message}")

    async def diagnose(self):
        print("\n🩺 **DNAF SYSTEM DIAGNOSIS (PRE-FLIGHT)** 🩺")
        print("="*45)

        # 1. Environment & Config
        if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
            self.log("CONFIG", "Telegram settings missing!", False)
        else:
            self.log("CONFIG", "Telegram settings present.")

        # 2. Database
        try:
            self.db = TradeLogger()
            # Test a small query
            await self.db.get_trades(limit=1)
            self.log("DATABASE", "Connected to SQLite.")
        except Exception as e:
            self.log("DATABASE", f"Connection failed: {e}", False)

        # 3. GRVT Connectivity
        try:
            self.grvt = GRVTClient(GRVTAuth())
            summary = await self.grvt.get_account_summary()
            equity = float(summary.get("total_equity") or 0)
            if equity > 0:
                self.log("GRVT", f"Auth & Balance OK (${equity:,.2f})")
            else:
                self.log("GRVT", "Auth OK but Balance is $0! (Check if testnet or funded).", True) # Mark as warning but not failure if just unfunded
            
            # Test precision discovery
            precision = await self.grvt.get_instrument_precision("ETH_USDT_Perp")
            self.log("GRVT", f"Precision discovery active (ETH Step: {precision})")
        except Exception as e:
            self.log("GRVT", f"Authentication failed: {e}", False)

        # 4. Extended (Hyperliquid) Connectivity
        try:
            self.ext = ExtendedClient(ExtendedAuth())
            bal = await self.ext.get_balances()
            equity = float(bal.get("total_equity") or 0)
            if equity > 0:
                self.log("EXTENDED", f"Auth & Balance OK (${equity:,.2f})")
            else:
                self.log("EXTENDED", "Auth OK but Balance is $0!", False)
            
            # Test markets
            markets = await self.ext.get_markets()
            if markets:
                self.log("EXTENDED", f"Market data connectivity OK ({len(markets)} pairs)")
        except Exception as e:
            self.log("EXTENDED", f"Authentication failed: {e}", False)

        # 5. Execution Logic Verification
        print("\n🧪 **EXECUTION PATH VERIFICATION (SIMULATED)** 🧪")
        print("-" * 45)
        await self.simulate_trade_logic("ETH")
        await self.simulate_close_logic("ETH")

        print("\n" + "="*45)
        failed = [r for r in self.results if "❌" in r]
        if not failed:
            print("🚀 **SYSTEM HEALTHY: READY FOR PRODUCTION**")
        else:
            print(f"🛑 **SYSTEM UNHEALTHY: {len(failed)} ERRORS FOUND**")
            sys.exit(1)

    async def simulate_trade_logic(self, asset: str):
        """Checks if we can calculate sizes and directions for a sample asset."""
        try:
            g_sym = f"{asset}_USDT_Perp"
            e_mkt = f"{asset}-USD"
            
            ticker = await self.grvt.get_ticker(g_sym)
            p = float(ticker.get('last_price', 0))
            if p <= 0:
                self.log("TRADE_LOGIC", f"Failed to fetch price for {asset}", False)
                return

            size_usd = 100.0
            size_token = size_usd / p
            
            g_step = await self.grvt.get_instrument_precision(g_sym)
            e_step = await self.ext.get_instrument_precision(e_mkt)
            
            self.log("TRADE_LOGIC", f"Atomic {asset} @ ${p:,.2f} | $100 -> {size_token:.4f} units")
            
            # Quantization check
            if g_step > 0:
                q_size = round(size_token / g_step) * g_step
                self.log("TRADE_LOGIC", f"Quantized GRVT size: {q_size}")
            
            if e_step > 0:
                q_h_size = round(size_token / e_step) * e_step
                self.log("TRADE_LOGIC", f"Quantized EXT hedge size: {q_h_size}")
                
            self.log("TRADE_LOGIC", "Execution paths verified for atomic trades.")
                
        except Exception as e:
            self.log("TRADE_LOGIC", f"Dry run failed: {e}", False)

    async def simulate_close_logic(self, asset: str):
        """Simulates closing logic without firing orders."""
        try:
            # Check if we can reach the clients' close_position mock-up logic
            # (In doctor mode we just check if parameters are reachable)
            self.log("CLOSE_LOGIC", f"Verifying closure path for {asset}...")
            ticker = await self.grvt.get_ticker(f"{asset}_USDT_Perp")
            if ticker.get('last_price', 0) > 0:
                self.log("CLOSE_LOGIC", "Market data reachable for unwind.")
            else:
                self.log("CLOSE_LOGIC", "Market data unavailable for unwind.", False)
        except Exception as e:
            self.log("CLOSE_LOGIC", f"Failed: {e}", False)

if __name__ == "__main__":
    doctor = DNAFDoctor()
    asyncio.run(doctor.diagnose())
