import asyncio
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def check():
    auth = ExtendedAuth()
    client = ExtendedClient(auth)
    await client._ensure_markets()
    
    m = client.markets_dict.get("ATOM-USD")
    if m:
        print(f"ATOM-USD Stats: {m.market_stats.__dict__}")
        rate = await client.get_funding_rate("ATOM-USD")
        print(f"ATOM-USD Funding Rate: {rate}")
    else:
        print("ATOM-USD not found in markets_dict")

if __name__ == "__main__":
    asyncio.run(check())
