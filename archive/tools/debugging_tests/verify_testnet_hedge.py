import asyncio
import logging
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.extended import ExtendedAuth

logging.basicConfig(level=logging.INFO)

async def diagnostic():
    print("🔍 --- EXTENDED VPS DIAGNOSTIC ---")
    auth = ExtendedAuth()
    print(f"📡 Environment: {auth.env}")
    print(f"🔑 Vault ID in .env: {auth.vault_id}")
    
    client = ExtendedClient(auth)
    
    try:
        print("\n💰 Checking Connection & Balance...")
        bal = await client.sdk_client.account.get_balance()
        if bal and bal.data:
            print(f"✅ Connection Successful!")
            # Inspect the data object to find the vault
            data_dict = bal.data.__dict__ if hasattr(bal.data, '__dict__') else str(bal.data)
            print(f"🏛 Balance Data: {data_dict}")
        else:
            print("❌ Failed to fetch balance. Check API keys.")
            return

        print("\n🚀 Executing Test Order (0.01 ETH)...")
        # We use a try/except specifically for the order to catch the exact error
        try:
            res = await client.place_market_order("ETH-USD", "BUY", "0.01")
            if "error" in res:
                print(f"❌ ORDER FAILED: {res['error']}")
            else:
                print(f"✅ SUCCESS! Order ID: {res.get('id')}")
                print("   The signature is valid!")
        except Exception as order_err:
            print(f"❌ ORDER CRASH: {order_err}")

    except Exception as e:
        print(f"🔥 FATAL: {e}")

    await client.sdk_client.close()

if __name__ == "__main__":
    asyncio.run(diagnostic())
