import asyncio
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def main():
    auth = ExtendedAuth()
    client = ExtendedClient(auth)
    
    print("Inspecting sdk_client.markets_info...")
    m_info = client.sdk_client.markets_info
    print(f"Attributes: {[a for a in dir(m_info) if not a.startswith('_')]}")
    
    print("\nTrying get_markets()...")
    try:
        resp = await m_info.get_markets()
        print(f"get_markets() Success: {type(resp)}")
        if hasattr(resp, 'data'):
            print(f"Data length: {len(resp.data)}")
    except Exception as e:
        print(f"get_markets() Failed: {e}")

if __name__ == "__main__":
    asyncio.run(main())
