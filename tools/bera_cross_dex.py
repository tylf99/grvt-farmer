import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime

async def bera_audit_cross_dex():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    print(f"🕵️ --- CROSS-DEX BERA TRADE AUDIT ---")
    
    # 1. Get EXT Details (Anchor)
    ext_bera = None
    try:
        resp = await e_client.sdk_client.account.get_positions_history(limit=20)
        if resp.data:
            for p in resp.data:
                if "BERA" in getattr(p, 'market', ''):
                    ext_bera = p
                    break
    except: pass

    if not ext_bera:
        print("❌ Could not find latest BERA trade on EXT.")
        return

    ts_open = int(getattr(ext_bera, 'created_time', 0))
    ts_close = int(getattr(ext_bera, 'closed_time', 0))
    dt_open = datetime.fromtimestamp(ts_open / 1000).strftime('%Y-%m-%d %H:%M')
    dt_close = datetime.fromtimestamp(ts_close / 1000).strftime('%Y-%m-%d %H:%M')

    print(f"\n[EXT] BERA-USD (Trade: {ext_bera.id})")
    print(f"  Timeline: {dt_open} -> {dt_close}")
    bd = getattr(ext_bera, 'realised_pnl_breakdown', None)
    print(f"  Price PnL: ${float(getattr(bd, 'trade_pnl', 0)):.4f}")
    print(f"  Funding:   ${float(getattr(bd, 'funding_fees', 0)):.4f}")
    print(f"  Fees:      ${float(getattr(bd, 'open_fees', 0) + getattr(bd, 'close_fees', 0)):.4f}")
    print(f"  NET EXT:   ${float(getattr(ext_bera, 'realised_pnl', 0)):.4f}")

    # 2. Get GRVT Details
    print(f"\n[GRVT] Searching for BERA offsets in window...")
    grvt_realized = 0.0
    grvt_fees = 0.0
    grvt_funding = 0.0
    
    try:
        # Search all-time fills to see why 0 was returned
        # Use _post to be safe
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": g_auth.account_id, "limit": 1000}
        resp_g = await g_client.raw_client._post(True, path, body)
        
        if "result" in resp_g:
            print(f"  Found {len(resp_g['result'])} total fills on GRVT.")
            for f in resp_g["result"]:
                asset = f.get("instrument", "").split("_")[0]
                if asset == "BERA":
                    ts = int(f.get("event_time", 0)) // 1000000
                    # Check if it falls within the window (with some buffer)
                    if ts >= (ts_open - 60000) and ts <= (ts_close + 60000):
                        rpnl = float(f.get("realized_pnl", 0))
                        fee = float(f.get("fee", 0))
                        grvt_realized += rpnl
                        grvt_fees += fee
                        print(f"    Fill: {f.get('trade_id')} | Price: {f.get('price')} | Sz: {f.get('size')} | rPnL: {rpnl}")
        else:
            print("  ⚠️ No fills found in result.")

        # GRVT Funding for BERA
        f_path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        # BERA_USDT_Perpetual
        f_body = {"sub_account_id": g_auth.account_id, "start_time": str(ts_open * 1000000), "limit": 1000}
        f_resp = await g_client.raw_client._post(True, f_path, f_body)
        if "result" in f_resp:
            for item in f_resp["result"]:
                if "BERA" in item.get("instrument", ""):
                    grvt_funding += float(item.get("amount", 0))

    except Exception as e:
        print(f"  ❌ GRVT Error: {e}")

    print(f"\n[GRVT] BERA Analysis:")
    print(f"  Realized (Price): ${grvt_realized:.4f}")
    print(f"  Fees:             -${grvt_fees:.4f}")
    print(f"  Funding:          ${grvt_funding:.4f}")
    print(f"  NET GRVT:         ${(grvt_realized - grvt_fees + grvt_funding):.4f}")

    print(f"\n🌎 --- TOTAL CROSS-DEX PROFIT ---")
    total = float(ext_bera.realised_pnl) + (grvt_realized - grvt_fees + grvt_funding)
    print(f"  COMBINED PnL: ${total:+.4f}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(bera_audit_cross_dex())
