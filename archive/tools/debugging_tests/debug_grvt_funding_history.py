
import asyncio
import os
import json
from dotenv import load_dotenv
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

async def main():
    load_dotenv()
    
    # Initialize Auth
    auth = GRVTAuth()
    
    # Initialize Client
    client = GRVTClient(auth=auth)
    
    # Wait a bit for _ensure_stream_auth if needed (though we only need REST here)
    await asyncio.sleep(1)
    
    print("Fetching funding payments...")
    payments = await client.get_funding_payments(limit=100)
    
    print(f"Total payments found: {len(payments)}")
    
    ena_payments = [p for p in payments if p.get('instrument') == 'ENA_USDT_Perp']
    print(f"Found {len(ena_payments)} ENA payments.")
    
    for p in ena_payments:
        print(json.dumps(p, indent=2))

if __name__ == "__main__":
    asyncio.run(main())
