import asyncio
import logging
import json
from dnaf.config import settings
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)

async def probe_ext_trades():
    print("--- DIAGNOSTIC: PROBING EXT TRADES ---")
    
    # Init Client
    e_auth = ExtendedAuth(
        api_key=settings.ext_active_api_key,
        stark_key=settings.ext_active_stark,
        vault_id=settings.ext_active_vault,
        env=settings.ENV
    )
    
    ext = ExtendedClient(e_auth)
    
    try:
        print(f"Fetching last 5 trades for Vault: {e_auth.vault_id}")
        trades = await ext.get_trades(limit=5)
        
        print(f"Found {len(trades)} trades.")
        
        for i, t in enumerate(trades):
            print(f"\n--- Trade #{i+1} ---")
            # Print type
            print(f"Type: {type(t)}")
            
            # If it's a dict, print keys and values
            if isinstance(t, dict):
                print(json.dumps(t, indent=2, default=str))
            else:
                # If object, try __dict__ or dir
                try:
                    print(json.dumps(t.__dict__, indent=2, default=str))
                except:
                    print(f"Raw: {t}")
                    
    except Exception as e:
        print(f"Error fetching trades: {e}")
    finally:
        await ext.close()

if __name__ == "__main__":
    asyncio.run(probe_ext_trades())
