import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def debug_markets():
    # GRVT
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    await g_client._ensure_instruments()
    print("--- GRVT Instruments ---")
    print(sorted(list(g_client.instruments.keys())))
    
    # EXT
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    await e_client._ensure_markets()
    print("\n--- Extended Markets ---")
    print(sorted(list(e_client.markets_dict.keys())))

if __name__ == "__main__":
    asyncio.run(debug_markets())
