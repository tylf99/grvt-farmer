import asyncio
import os
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth
from dotenv import load_dotenv

async def verify_funding():
    load_dotenv()
    auth = GRVTAuth(
        account_id=os.getenv("GRVT_ACCOUNT_ID"),
        private_key=os.getenv("GRVT_PRIVATE_KEY"),
        api_key=os.getenv("GRVT_API_KEY"),
        env="production"
    )
    client = GRVTClient(auth)
    
    print("Fetching funding payments...")
    payments = await client.get_funding_payments(limit=10)
    if not payments:
        print("No funding payments found (or error).")
    else:
        print(f"Found {len(payments)} payments.")
        for p in payments:
            print(f"- {p.get('instrument')}: {p.get('amount')} (Time: {p.get('time')})")

    await client.close()

if __name__ == "__main__":
    asyncio.run(verify_funding())
