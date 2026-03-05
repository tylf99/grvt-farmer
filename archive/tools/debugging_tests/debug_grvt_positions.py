import asyncio
import json
from decimal import Decimal
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

async def main():
    grvt = GRVTClient(GRVTAuth())
    print("Fetching GRVT Positions...")
    resp = await grvt.get_positions()
    
    def default(obj):
        if isinstance(obj, Decimal):
            return str(obj)
        raise TypeError
        
    print(json.dumps(resp, indent=2, default=default))
    await grvt.close()

if __name__ == "__main__":
    asyncio.run(main())
