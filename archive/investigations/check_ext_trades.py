import asyncio
import os
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.config import settings

async def main():
    print(f"ENV: {settings.ENV}")
    print(f"STARK KEY PRESENT: {bool(settings.ext_active_stark)}")
    
    if not settings.ext_active_stark:
        print("Error: STARK KEY is missing. Check .env")
        return

    # Load Mainnet Config
    auth = ExtendedAuth(
        stark_key=str(settings.ext_active_stark),
        api_key=str(settings.ext_active_api_key),
        vault_id=str(settings.ext_active_vault),
        env=settings.ENV
    )
    client = ExtendedClient(auth)
    
    print("Fetching last 20 trades from Extended...")
    trades = await client.get_trades(limit=20)
    found = False
    for t in trades:
        if hasattr(t, '__dict__'):
            t = t.__dict__
        if "LINEA" in str(t.get('market_name', '')):
             print(f"MATCH: {t}")
             found = True
    
    if not found:
        print("No LINEA trades found in last 20.")
        # Print one example trade to see format
        if trades:
            e = trades[0].__dict__ if hasattr(trades[0], '__dict__') else trades[0]
            print(f"Example Trade: {e}")
    
    await client.close()

if __name__ == "__main__":
    asyncio.run(main())
