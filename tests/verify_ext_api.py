import asyncio
import os
import sys
import logging
from dotenv import load_dotenv

# Ensure dnaf module is findable
sys.path.append(os.getcwd())

from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.config import settings

# Configure logging to see the URLs being called
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def test_api():
    print("--- EXTENDED API CONNECTIVITY TEST ---")
    load_dotenv()
    
    # Use Mainnet config as that is what the VPS is using
    auth = ExtendedAuth(
        stark_key=str(settings.EXTENDED_MAINNET_STARK_KEY),
        api_key=str(settings.EXTENDED_MAINNET_API_KEY),
        vault_id=str(settings.EXTENDED_MAINNET_VAULT_ID),
        env="mainnet"
    )
    client = ExtendedClient(auth)
    
    endpoints = [
        ("get_balances", client.get_balances),
        ("get_positions", client.get_positions),
        ("get_markets", client.get_markets)
    ]
    
    for name, func in endpoints:
        print(f"\nTesting {name}...")
        try:
            start_time = asyncio.get_event_loop().time()
            resp = await func()
            end_time = asyncio.get_event_loop().time()
            latency = (end_time - start_time) * 1000
            
            if isinstance(resp, dict) and "error" in resp:
                print(f"❌ {name} Failed: {resp['error']}")
            else:
                print(f"✅ {name} Success ({latency:.0f}ms)")
                if name == "get_balances":
                    print(f"   Equity: ${resp.get('total_equity', 0):.2f}")
                elif name == "get_positions":
                    count = len(resp.get("positions", []))
                    print(f"   Positions: {count}")
        except Exception as e:
            print(f"❌ {name} Exception: {e}")
            
    await client.close()
    print("\n--- TEST COMPLETE ---")

if __name__ == "__main__":
    asyncio.run(test_api())
