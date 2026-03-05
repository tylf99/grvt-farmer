import asyncio
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

async def main():
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    print("--- EXT Account Methods ---")
    for m in dir(e_client.sdk_client.account):
        if not m.startswith("_"):
            print(f"  {m}")
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    print("\n--- GRVT Raw Client Methods ---")
    for m in dir(g_client.raw_client):
        if not m.startswith("_"):
            print(f"  {m}")
            
    await e_client.close()
    await g_client.close()

if __name__ == "__main__":
    asyncio.run(main())
