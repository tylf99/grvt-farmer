import asyncio
import os
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from dnaf.monitor.shadow import ShadowMonitor
from dnaf.config import settings
from dotenv import load_dotenv

async def run_audit():
    load_dotenv()
    
    # Use settings directly as the bot does
    g_auth = GRVTAuth()
    e_auth = ExtendedAuth()
    
    g = GRVTClient(g_auth)
    e = ExtendedClient(e_auth)
    
    shadow = ShadowMonitor(g, e)
    
    # Debug: Print raw GRVT positions
    grvt_raw = await g.get_positions()
    print("\n--- RAW GRVT POSITIONS (DEBUG) ---")
    for p in grvt_raw:
        print(f"Position Keys: {p.keys()}")
        if 'instrument_info' in p:
             print(f"  Instrument Info type: {type(p['instrument_info'])}")
             print(f"  Instrument Info: {p['instrument_info']}")
    
    audit = await shadow.audit_delta_neutrality()
    
    print("\n--- SHADOW AUDIT REPORT ---")
    print(f"Status: {audit['status']}")
    print(f"Total Imbalance: {audit['delta_imbalance']}\n")
    
    for symbol, data in audit['positions'].items():
        print(f"Asset: {symbol}")
        print(f"  GRVT: {data['grvt']:>10.4f}")
        print(f"  EXT:  {data['ext']:>10.4f}")
        print(f"  NET:  {data['net_delta']:>10.4f}")
        if abs(data['net_delta']) > 0.0001:
             print("  ⚠️ DESYNC DETECTED!")
        print("-" * 25)
        
    await g.close()
    await e.close()

if __name__ == "__main__":
    asyncio.run(run_audit())
