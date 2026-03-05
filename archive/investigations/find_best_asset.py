import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def find_best_apy():
    load_dotenv()
    
    # Init Clients
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    common = ['AAVE', 'ADA', 'ARB', 'ASTER', 'ATOM', 'AVAX', 'AVNT', 'BCH', 'BERA', 'BNB', 'BTC', 'CRV', 'DOGE', 'DOT', 'EIGEN', 'ENA', 'ETH', 'FARTCOIN', 'FIL', 'HYPE', 'IP', 'JUP', 'KAITO', 'LDO', 'LINEA', 'LINK', 'LIT', 'LTC', 'MNT', 'MON', 'MOODENG', 'NEAR', 'ONDO', 'OP', 'PENDLE', 'PENGU', 'POPCAT', 'PUMP', 'RESOLV', 'SEI', 'SOL', 'STRK', 'SUI', 'TAO', 'TON', 'TRUMP', 'UNI', 'VIRTUAL', 'WIF', 'WLD', 'WLFI', 'XPL', 'XRP', 'ZEC']
    
    results = []
    print(f"Scanning {len(common)} assets...")
    
    for asset in common:
        try:
            g_sym = f"{asset}_USDT_Perp"
            e_sym = f"{asset}-USD"
            
            # Fetch Rates
            g_rate = await g_client.get_funding_rate(g_sym)
            e_rate = await e_client.get_funding_rate(e_sym)
            
            g_apy = float(g_rate) * 24 * 365 * 100
            e_apy = float(e_rate) * 24 * 365 * 100
            
            # Net APY for Long GRVT / Short Ext:
            net_a = e_apy - g_apy # Receive Ext, Pay GRVT (if positive)
            
            # Net APY for Short GRVT / Long Ext:
            net_b = g_apy - e_apy # Receive GRVT, Pay Ext (if positive)
            
            best_net = max(net_a, net_b)
            results.append({
                "asset": asset,
                "net": best_net,
                "direction": "LONG_GRVT_SHORT_EXT" if net_a >= net_b else "SHORT_GRVT_LONG_EXT"
            })
        except:
            continue
            
    # Sort by best net
    results.sort(key=lambda x: x['net'], reverse=True)
    
    print("\n--- TOP OPPORTUNITIES ---")
    for r in results[:5]:
        print(f"{r['asset']}: {r['net']:.2f}% ({r['direction']})")
    
    if results:
        best = results[0]
        print(f"\nRecommended Verification Trade: {best['asset']} at {best['net']:.2f}%")
        return best
    return None

if __name__ == "__main__":
    asyncio.run(find_best_apy())
