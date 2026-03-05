import asyncio
import json
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from decimal import Decimal

class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            return str(obj)
        return super(DecimalEncoder, self).default(obj)

async def main():
    auth = ExtendedAuth()
    client = ExtendedClient(auth)
    
    print("Fetching Extended Markets...")
    markets = await client.get_markets()
    print(f"Found {len(markets)} markets.")
    
    if len(markets) > 0:
        m = markets[0]
        print("\n--- Market Object Sample ---")
        print(f"Type: {type(m)}")
        # Print directory to see attributes
        print(f"Attributes: {[a for a in dir(m) if not a.startswith('_')]}")
        # Try to show instance dict
        try:
            print(f"Data: {m.__dict__}")
        except:
            print("No __dict__ available.")

if __name__ == "__main__":
    asyncio.run(main())
