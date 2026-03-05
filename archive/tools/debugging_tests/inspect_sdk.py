from x10.perpetual.trading_client.trading_client import PerpetualTradingClient
from x10.perpetual.configuration import TESTNET_CONFIG
from x10.perpetual.accounts import StarkPerpetualAccount
from fast_stark_crypto import get_public_key
import asyncio

async def inspect():
    print("🔍 Inspecting SDK Client...")
    
    # Mock account
    pk = "REDACTED_PRIVATE_VALUE"
    pub = hex(get_public_key(int(pk, 16)))
    acc = StarkPerpetualAccount(vault=1, private_key=pk, public_key=pub, api_key="test")
    
    client = PerpetualTradingClient(TESTNET_CONFIG, acc)
    
    print(f"\nSDK Client type: {type(client)}")
    print(f"Account Module type: {type(client.account)}")
    
    print("\nMethods in client.account:")
    for method in dir(client.account):
        if not method.startswith("_"):
            print(f" - {method}")

if __name__ == "__main__":
    asyncio.run(inspect())
