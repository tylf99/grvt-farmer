import asyncio
import logging
import json
from dnaf.config import settings
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(message)s')

async def run_probe():
    target_order_id = "1334447865247616589787188014898112241"
    print(f"\n🕵️‍♀️ PROBING SPECIFIC ORDER: {target_order_id}")
    print("==================================================")
    
    # 1. Initialize Client
    try:
        g_auth = GRVTAuth(
            api_key=settings.grvt_active_api_key,
            account_id=settings.grvt_active_subaccount,
            env=settings.ENV
        )
        grvt = GRVTClient(g_auth)
        
    except Exception as e:
        print(f"❌ CRITICAL INIT FAILURE: {e}")
        return

    # 2. Fetch Order Details
    try:
        print(f"Sub-Account: {settings.grvt_active_subaccount}")
        
        # Try 1: Wrapper with int
        print(f"Attempt 1: Wrapper with int(order_id)")
        try:
            # Cast to int because it's a huge number
            oid_int = int(target_order_id)
            order = await grvt.get_order(order_id=oid_int)
            print(json.dumps(order, indent=2, default=str))
            if "error" not in order:
                return # Success
        except Exception as e:
            print(f"Attempt 1 failed: {e}")

        # Try 2: Raw Request with int
        from pysdk import grvt_raw_types as types
        print(f"\nAttempt 2: Raw Client with explicit types")
        req = types.ApiGetOrderRequest(
            sub_account_id=int(settings.grvt_active_subaccount),
            order_id=int(target_order_id)
        )
        resp = await grvt.raw_client.get_order_v1(req)
        if hasattr(resp, 'result'):
            print(json.dumps(resp.result.__dict__, indent=2, default=str))
        else:
            print(f"Raw Response: {resp}")
            
    except Exception as e:
        print(f"❌ API REQUEST FAILED: {e}")

    await grvt.close()
    print("\n==================================================")

if __name__ == "__main__":
    asyncio.run(run_probe())
