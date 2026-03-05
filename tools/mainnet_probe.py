import asyncio
import logging
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.config import settings

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

async def check_mainnet():
    print(f"🚀 MAINNET CONNECTIVITY PROBE (Environment: {settings.ENV})")
    
    # 1. Check GRVT
    try:
        grvt_auth = GRVTAuth()
        print(f"🔑 GRVT Account ID: {grvt_auth.account_id}")
        grvt = GRVTClient(grvt_auth)
        summary = await grvt.get_account_summary()
        equity_val = summary.get("total_equity", 0)
        equity = float(equity_val)
        print(f"✅ GRVT Connected. Total Equity: ${equity:,.2f}")
        
        # Min Size for BTC
        symbol = "BTC_USDT_Perp"
        precision = await grvt.get_instrument_precision(symbol)
        tick = await grvt.get_instrument_tick_size(symbol)
        lev = await grvt.get_leverage_limit(symbol)
        print(f"📊 BTC Market Info (GRVT):")
        print(f"   Symbol: {symbol}")
        print(f"   Min Size: {precision}")
        print(f"   Quote Tick: {tick}")
        print(f"   Max Leverage: {lev}")
    except Exception as e:
        print(f"❌ GRVT Connection Failed: {e}")

    # 2. Check Extended
    try:
        ext_auth = ExtendedAuth()
        print(f"🔑 Extended Vault ID: {ext_auth.vault_id}")
        ext = ExtendedClient(ext_auth)
        bal_resp = await ext.sdk_client.account.get_balance()
        if bal_resp and bal_resp.data:
            equity = bal_resp.data.equity
            print(f"✅ Extended Connected. Total Equity: ${equity:,.2f}")
            
            # Fetch BTC market info to see min size
            markets = await ext.get_markets()
            btc_market = next((m for m in markets if m.name == "BTC-USD"), None)
            if btc_market:
                print(f"📊 BTC-USD Market Info (EXT):")
                print(f"   Min Size: {btc_market.trading_config.min_order_size}")
                print(f"   Tick Size: {btc_market.trading_config.min_price_change}")
        else:
            print("❌ Extended Balance Fetch returned no data.")
    except Exception as e:
        print(f"❌ Extended Connection Failed: {e}")

if __name__ == "__main__":
    asyncio.run(check_mainnet())
