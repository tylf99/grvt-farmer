import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from pysdk import grvt_raw_types as types

async def inspect():
    auth = GRVTAuth()
    client = GRVTClient(auth)
    await client._ensure_instruments()
    
    inst = list(client.instruments.values())[0]
    print(f"Attributes of Instrument: {[a for a in dir(inst) if not a.startswith('_')]}")
    print(f"Full dict: {inst.__dict__}")

if __name__ == "__main__":
    asyncio.run(inspect())
