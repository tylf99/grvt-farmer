import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dnaf.alerts.telegram import TelegramAlerts

# Mock App to simulate the Terminal environment
class MockApp:
    def __init__(self, grvt, ext, db, telegram):
        self.grvt = grvt
        self.ext = ext
        self.db = db
        self.telegram = telegram
        self.positions_data = []

    def log_msg(self, msg):
        print(f"[LOG] {msg}")

    # The actual logic we want to verify (from cli_terminal.py)
    async def action_close_position(self, target_asset):
        self.log_msg(f"🚨 INITIATING HARDENED UNWIND FOR: {target_asset}")
        
        # 1. Log UNWIND_PENDING to DB
        trade_id = await self.db.log_trade(
            pair=target_asset,
            grvt_id="PENDING",
            ext_id="PENDING",
            side="UNWIND",
            size=0.0,
            p_grvt=0.0,
            p_ext=0.0,
            delta=0.0,
            status="UNWIND_PENDING"
        )

        # 2. Find All Legs
        targets = [p for p in self.positions_data if p['asset'] == target_asset]
        if not targets:
            self.log_msg("No positions found to close.")
            await self.db.update_trade_status(trade_id, "FAILED", ext_order_id="NO_LEGS")
            return

        await self.telegram.send_message(f"🚨 **TESTNET UNWIND INITIATED**: {target_asset}")

        # 3. Execute Closes with Persistent Retries
        grvt_id = "none"
        ext_id = "none"
        close_size = 0.0
        
        for p in targets:
            dex = p['dex']
            size = p['size']
            side = p['side']
            asset = p['asset']
            close_size = max(close_size, size)
            
            self.log_msg(f"  > Closing {dex} {side} {size} {asset}...")
            
            max_retries = 3
            success = False
            for attempt in range(max_retries):
                try:
                    res = None
                    if dex == "GRVT":
                        inst = f"{asset}_USDT_Perp"
                        res = await self.grvt.close_position(inst, size, side)
                        grvt_id = res.get('order_id', 'err')
                    elif dex == "EXT":
                        mkt = f"{asset}-USD"
                        res = await self.ext.close_position(mkt, size, side)
                        ext_id = res.get('order_id', 'err')
                    
                    self.log_msg(f"    🚀 {dex} Close Order Sent: {grvt_id if dex=='GRVT' else ext_id} (Attempt {attempt+1})")
                    success = True
                    break
                except Exception as e:
                    self.log_msg(f"    ⚠️ {dex} Close Attempt {attempt+1} Failed: {e}")
                    if attempt == max_retries - 1:
                        await self.telegram.send_message(f"🚨 **FATAL TESTNET FAILURE**: {dex} Unwind failed.")
                    else:
                        await asyncio.sleep(1)
            
            if not success:
                await self.db.update_trade_status(trade_id, "UNWIND_FAILED", ext_order_id=ext_id if dex=="EXT" else grvt_id)
                return

        # 4. Final Update
        await self.db.update_trade_status(trade_id, "COMPLETE", ext_order_id=ext_id)
        await self.db.update_trade_size(trade_id, float(close_size))
        
        self.log_msg("✅ UNWIND SEQUENCE COMPLETE")
        await self.telegram.send_message(f"✅ **TESTNET UNWIND SUCCESS**: {target_asset}")

async def run_test():
    load_dotenv()
    from dnaf.config import settings
    
    # Explicitly use Testnet keys from .env
    auth_g = GRVTAuth(
        api_key=os.getenv("GRVT_API_KEY"),
        private_key=os.getenv("GRVT_PRIVATE_KEY"),
        account_id=os.getenv("GRVT_TRADING_ACCOUNT_ID"),
        env="testnet"
    )
    auth_e = ExtendedAuth(
        api_key=os.getenv("EXTENDED_API_KEY"),
        stark_key=os.getenv("EXTENDED_STARK_KEY"),
        vault_id=os.getenv("EXTENDED_VAULT_ID"),
        env="testnet"
    )
    
    grvt = GRVTClient(auth_g)
    ext = ExtendedClient(auth_e)
    db = TradeLogger()
    telegram = TelegramAlerts()
    
    await db.init_db()
    app = MockApp(grvt, ext, db, telegram)
    
    asset = "BTC"
    size_usd = 100.0 # Testnet size
    
    print(f"--- STARTING TESTNET VERIFICATION ({asset}) ---")
    
    # 0. Check Balances
    balance_g = await grvt.get_balances()
    balance_e = await ext.get_balances()
    
    usdt_bal = next((b.get('available', 0) for b in balance_g if b.get('currency') == 'USDT'), 0)
    usdc_bal = balance_e.get('total_equity', 0)
    
    print(f"Balances: GRVT=${usdt_bal}, EXT=${usdc_bal}")
    
    # 1. Open Trade (Aggressive Limit Style for Market behave)
    # We assume the user has enough balance on Testnet
    price_info = await grvt.get_ticker(f"{asset}_USDT_Perp")
    price = float(price_info['last_price'])
    size_token = size_usd / price
    
    # Aggressive offset to ensure immediate fill (Market-like)
    limit_price = price * 1.05 if asset == "BTC" else price * 1.1 
    # Wait, if we are SELLING, we should price LOWER.
    limit_price = price * 0.95 
    
    print(f"Opening position: {asset} {size_token:.4f} @ ${limit_price} (Market-like)")
    # Leg 1: GRVT SELL (Short)
    res_g = await grvt.place_limit_order(f"{asset}_USDT_Perp", "SELL", str(size_token), str(limit_price), post_only=False)
    g_id = res_g.get('order_id', 'err')
    
    # Leg 2: EXT BUY (Long)
    res_e = await ext.place_market_order(f"{asset}-USD", "BUY", str(size_token))
    e_id = res_e.get('order_id', 'err')
    
    print(f"Position Open. GRVT_ID={g_id}, EXT_ID={e_id}")
    
    # Populate app positions
    app.positions_data = [
        {'dex': 'GRVT', 'asset': asset, 'size': size_token, 'side': 'SHORT', 'id': 'row1'},
        {'dex': 'EXT', 'asset': asset, 'size': size_token, 'side': 'LONG', 'id': 'row2'}
    ]
    
    await asyncio.sleep(2) # Buffer
    
    # 2. RUN HARDENED UNWIND
    await app.action_close_position(asset)
    
    # 3. VERIFY DB
    trades = await db.get_trades(limit=1)
    if trades:
        t = trades[0]
        print(f"Final DB Record: {t['status']} | EXT_ID={t['ext_order_id']} | size={t['size']}")
    
    print("--- TESTNET VERIFICATION COMPLETE ---")

if __name__ == "__main__":
    asyncio.run(run_test())
