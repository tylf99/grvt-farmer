#!/usr/bin/env python3
"""
Pull current balances from both platforms.
"""
import asyncio
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient


async def main():
    load_dotenv()
    
    print("=== CURRENT BALANCE AUDIT ===")
    
    g_client = GRVTClient(GRVTAuth())
    e_client = ExtendedClient(ExtendedAuth())
    
    # Get current GRVT balance
    print("\n1. Fetching current GRVT balance...")
    grvt_balances = await g_client.get_balances()
    print(f"   GRVT Balances: {grvt_balances}")
    
    # Get GRVT account summary
    print("\n2. Fetching GRVT account summary...")
    grvt_summary = await g_client.get_account_summary()
    print(f"   GRVT Summary: {grvt_summary}")
    
    # Get current EXT balance
    print("\n3. Fetching current EXT balance...")
    ext_balance = await e_client.get_balances()
    print(f"   EXT Balance: {ext_balance}")
    
    await g_client.close()
    await e_client.close()


if __name__ == "__main__":
    asyncio.run(main())
