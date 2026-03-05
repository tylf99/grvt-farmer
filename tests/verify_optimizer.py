import asyncio
import logging
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.strategy.optimizer import MarketOptimizer

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

async def verify_optimizer():
    grvt_client = GRVTClient(GRVTAuth())
    ext_client = ExtendedClient(ExtendedAuth())
    optimizer = MarketOptimizer(grvt_client, ext_client)
    
    scored_pairs = await optimizer.get_best_farming_pairs()
    
    print("\n--- Scored Pairs (Ranked by Cost) ---")
    print(f"{'Symbol':<10} | {'GRVT FR':<10} | {'EXT FR':<10} | {'Net Cost':<10} | {'Status'}")
    print("-" * 60)
    for p in scored_pairs[:10]: # Top 10
        status = "✅ SAFE" if p["is_safe"] else "⚠️ EXPENSIVE"
        print(f"{p['symbol']:<10} | {p['grvt_fr']:<10.6f} | {p['ext_fr']:<10.6f} | {p['net_cost']:<10.6f} | {status}")
    
    print(f"\nTotal Analyzed: {len(scored_pairs)}")

if __name__ == "__main__":
    asyncio.run(verify_optimizer())
