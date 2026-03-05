import asyncio
import os
import time
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from dnaf.monitor.shadow import ShadowMonitor
from dotenv import load_dotenv

async def robust_audit():
    load_dotenv()
    g_auth = GRVTAuth()
    e_auth = ExtendedAuth()
    g = GRVTClient(g_auth)
    e = ExtendedClient(e_auth)
    
    print("\nAttempting robust audit with retries...")
    
    grvt_raw = []
    for i in range(5):
        try:
            grvt_raw = await g.get_positions()
            # Check if it was a real response or an error-empty-list
            # If we know the user has positions, an empty list is suspicious
            if not grvt_raw:
                print(f"  [Attempt {i+1}] Received empty positions from GRVT. Retrying in 5s...")
                await asyncio.sleep(5)
                continue
            print(f"  [Attempt {i+1}] Successfully fetched {len(grvt_raw)} positions from GRVT.")
            break
        except Exception as err:
            print(f"  [Attempt {i+1}] Error: {err}. Retrying...")
            await asyncio.sleep(5)

    shadow = ShadowMonitor(g, e)
    # We'll use the already fetched grvt_raw to be certain
    # But ShadowMonitor calls it again. Let's monkeypatch it for this test
    original_get_positions = g.get_positions
    async def mock_get(): return grvt_raw
    g.get_positions = mock_get
    
    audit = await shadow.audit_delta_neutrality()
    
    print("\n--- ROBUST SHADOW AUDIT REPORT ---")
    print(f"Status: {audit['status']}")
    
    found_ena = False
    for symbol, data in audit['positions'].items():
        print(f"Asset: {symbol}")
        print(f"  GRVT: {data['grvt']:>10.4f}")
        print(f"  EXT:  {data['ext']:>10.4f}")
        print(f"  NET:  {data['net_delta']:>10.4f}")
        if "ENA" in symbol:
            found_ena = True
            if abs(data['net_delta']) < 0.0001:
                print("  ✅ ENA IS CORRECTLY HEDGED!")
            else:
                print("  ⚠️ ENA IS STILL DESYNCED!")
        print("-" * 25)
    
    if not found_ena:
        print("Asset: ENA-USD not found in either exchange's active positions.")

    g.get_positions = original_get_positions
    await g.close()
    await e.close()

if __name__ == "__main__":
    asyncio.run(robust_audit())
