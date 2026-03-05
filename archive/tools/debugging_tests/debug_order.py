import asyncio
import sys
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

async def check_order(order_id):
    auth = GRVTAuth()
    client = GRVTClient(auth)
    await auth.login()
    
    print(f"🔍 Checking GRVT Order: {order_id}...")
    status = await client.get_order(order_id=order_id)
    
    if "error" in status:
        print(f"❌ API ERROR: {status['error']}")
    else:
        print(f"✅ STATUS: {status.get('status')}")
        print(f"✅ FILLED: {status.get('filled_size')} / {status.get('size')}")
        print(f"✅ INSTRUMENT: {status.get('legs')[0].get('instrument') if status.get('legs') else 'N/A'}")
        print(f"RAW: {status}")
    
    await client.close()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python3 debug_order.py <order_id>")
        sys.exit(1)
    asyncio.run(check_order(sys.argv[1]))
