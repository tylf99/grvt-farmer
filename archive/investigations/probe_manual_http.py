import asyncio
import logging
import json
import httpx
from dnaf.config import settings
from dnaf.auth.grvt import GRVTAuth

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(message)s')

async def run_manual_probe():
    target_order_id_int = 1334447865247616589787188014898112241
    target_order_id_str = str(target_order_id_int)
    
    print(f"\n🕵️‍♀️ MANUAL HTTP PROBE: {target_order_id_int}")
    print("==================================================")
    
    # 1. Get Auth Cookie
    print("  > Authenticating...")
    auth = GRVTAuth(
        api_key=settings.grvt_active_api_key,
        account_id=settings.grvt_active_subaccount,
        env=settings.ENV
    )
    # We need to manually login to get the cookie value
    # But GRVTAuth doesn't expose login easily without Client.
    # We'll use the headers/cookies from a fresh session if possible, 
    # OR simpler: Use the SDK to get the cookie, then use httpx.
    
    from dnaf.connectors.grvt_client import GRVTClient
    client = GRVTClient(auth)
    # Force a request to populate cookies
    await client.get_account_summary()
    
    # Extract gravity cookie manually
    gravity_val = None
    for cookie in client.raw_client._session.cookie_jar:
         if cookie.key == "gravity":
             gravity_val = cookie.value
             print(f"  > Found Gravity Cookie: {gravity_val[:10]}...")
             break
             
    if not gravity_val:
        print("❌ Failed to get gravity cookie")
        return

    cookies = {"gravity": gravity_val}
    
    # 2. Prepare Direct Request
    url = "https://trades.grvt.io/full/v1/order"
    headers = {
        "Content-Type": "application/json",
        "X-Grvt-Account-Id": str(settings.grvt_active_subaccount)
    }
    
    # Payload 1: ID as Integer
    payload_int = {
        "sub_account_id": int(settings.grvt_active_subaccount),
        "order_id": target_order_id_int
    }
    
    # Payload 2: ID as String
    payload_str = {
        "sub_account_id": int(settings.grvt_active_subaccount),
        "order_id": target_order_id_str
    }
    
    print(f"  > Target URL: {url}")
    
    async with httpx.AsyncClient(cookies=cookies, verify=False) as http:
        # ATTEMPT 1: Integer
        print("\n  > Attempt 1: Sending Order ID as INTEGER...")
        try:
            resp = await http.post(url, json=payload_int, headers=headers)
            print(f"    Status: {resp.status_code}")
            print(f"    Response: {resp.text}")
        except Exception as e:
            print(f"    Error: {e}")

        # ATTEMPT 2: String
        print("\n  > Attempt 2: Sending Order ID as STRING...")
        try:
            resp = await http.post(url, json=payload_str, headers=headers)
            print(f"    Status: {resp.status_code}")
            print(f"    Response: {resp.text}")
        except Exception as e:
            print(f"    Error: {e}")

    await client.raw_client.close()
    print("\n==================================================")

if __name__ == "__main__":
    asyncio.run(run_manual_probe())
