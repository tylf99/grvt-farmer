import asyncio
import logging
from dnaf.config import settings
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.strategy.optimizer import MarketOptimizer

# Configure logging
logging.basicConfig(level=logging.INFO)

async def check_rates():
    print("--- DIAGNOSTIC: CHECKING AVAILABLE PAIRS ---")
    
    # Init Clients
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
    
    opt = MarketOptimizer(grvt, ext)
    
    pairs = await opt.get_overlapping_pairs()
    print(f"Overlapping Pairs Found: {len(pairs)}")
    
    valid = await opt.get_best_farming_pairs()
    print(f"Valid Liquid Pairs Found: {len(valid)}")
    
    print("Top 10 slice would be:")
    for i, p in enumerate(valid[:10]):
        print(f"  {i+1}. {p['symbol']}")
        
    await grvt.close()
    await ext.close()

if __name__ == "__main__":
    asyncio.run(check_rates())
