
import asyncio
import os
import json
from dotenv import load_dotenv
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

async def verify():
    load_dotenv()
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    print("Fetching positions from updated GRVTClient...")
    positions = await client.get_positions()
    
    if not positions:
        print("No active positions found.")
        return

    print(f"Found {len(positions)} positions.")
    for p in positions:
        instr = p.get('instrument')
        cum_fee = p.get('cumulative_fee')
        cum_funding = p.get('cumulative_realized_funding_payment')
        
        print(f"\nAsset: {instr}")
        print(f"  cumulative_fee: {cum_fee}")
        print(f"  cumulative_realized_funding_payment: {cum_funding}")
        
        if cum_fee is not None and cum_funding is not None:
             print("  ✅ Truth fields detected!")
        else:
             print("  ❌ MISSING truth fields!")

if __name__ == "__main__":
    asyncio.run(verify())
