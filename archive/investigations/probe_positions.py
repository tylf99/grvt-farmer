import asyncio
import logging
import os
from dnaf.config import settings
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth

# Configure logging to stdout
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("PROBE")

async def run_probe():
    print(f"--- 🔍 STARTING POSITION PROBE (ENV: {settings.ENV}) ---")
    
    # 1. Initialize Clients
    try:
        g_auth = GRVTAuth(
            api_key=settings.grvt_active_api_key,
            account_id=settings.grvt_active_subaccount,
            env=settings.ENV
        )
        e_auth = ExtendedAuth(
            api_key=settings.ext_active_api_key,
            stark_key=settings.ext_active_stark,
            vault_id=settings.ext_active_vault,
            env=settings.ENV
        )
        
        grvt = GRVTClient(g_auth)
        ext = ExtendedClient(e_auth)
        
        # ext lazy loads
        
    except Exception as e:
        print(f"❌ INIT FAILED: {e}")
        return

    # 2. Probe GRVT
    print(f"\n--- GRVT POSITIONS (SubAccount: {settings.grvt_active_subaccount}) ---")
    try:
        g_pos = await grvt.get_positions()
        if not g_pos:
            print("  (No open positions)")
        for p in g_pos:
            print(f"  {p.get('instrument')} | Size: {p.get('size')} | UPL: {p.get('unrealized_pnl')}")
    except Exception as e:
        print(f"  ❌ ERROR: {e}")

    # 3. Probe EXT
    print(f"\n--- EXT POSITIONS (Vault: {settings.ext_active_vault}) ---")
    try:
        e_resp = await ext.get_positions()
        e_pos = e_resp.get('positions', [])
        if not e_pos:
            print("  (No open positions)")
        for p in e_pos:
            print(f"  {p.get('market')} | Side: {p.get('side')} | Size: {p.get('size')} | UPL: {p.get('unrealised_pnl')}")
    except Exception as e:
        print(f"  ❌ ERROR: {e}")

    # 4. Probe Account Info
    print("\n--- ACCOUNT INFO ---")
    try:
        e_bal = await ext.get_balances()
        print(f"  EXT Equity: {e_bal.get('total_equity')}")
    except Exception as e:
        print(f"  EXT Info Error: {e}")

    await grvt.close()
    await ext.close()
    print("\n--- 🏁 PROBE COMPLETE ---")

if __name__ == "__main__":
    asyncio.run(run_probe())
