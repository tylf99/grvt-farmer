import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime

async def final_tally():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    since_ts = int(datetime.strptime("2026-01-13", "%Y-%m-%d").timestamp() * 1000)
    
    print(f"📊 --- FINAL ALL-TIME TALLY (SINCE JAN 13) ---")
    
    # 1. EXT Trades
    ext_pnl = 0.0
    ext_count = 0
    try:
        resp = await e_client.sdk_client.account.get_positions_history(limit=500)
        if resp.data:
            for p in resp.data:
                ts = int(p.created_time)
                if ts >= since_ts:
                    ext_pnl += float(p.realised_pnl)
                    ext_count += 1
    except: pass
    
    # 2. GRVT Trades
    grvt_pnl = 0.0
    grvt_count = 0
    try:
        # fill_history_v1
        resp = await g_client.raw_client.fill_history_v1({"sub_account_id": g_auth.account_id, "limit": 1000})
        if "result" in resp:
            for f in resp["result"]:
                ts = int(f.get("event_time", 0)) // 1000000
                if ts >= since_ts:
                    grvt_pnl += (float(f.get("realized_pnl", 0)) - float(f.get("fee", 0)))
                    grvt_count += 1
    except: pass
    
    # 3. GRVT Funding (Baseline approach)
    grvt_funding = 0.0
    try:
        baseline_ts = int(datetime.strptime("2026-01-14", "%Y-%m-%d").timestamp() * 1000000000)
        resp = await g_client.raw_client.funding_payment_history_v1({"sub_account_id": g_auth.account_id, "start_time": str(baseline_ts), "limit": 1000})
        if hasattr(resp, "result") and resp.result:
            for item in resp.result:
                grvt_funding += float(item.amount or 0)
    except: pass

    # 4. Total State
    g_summary = await g_client.get_account_summary()
    e_bal = await e_client.get_balances()
    total_equity = float(g_summary.get("total_equity", 0)) + float(e_bal.get("total_equity", 0))
    
    total_realized = ext_pnl + grvt_pnl + grvt_funding # Combined realized
    
    print(f"\nEXT Total Realized:   ${ext_pnl:+,.2f} ({ext_count} trades)")
    print(f"GRVT Total Realized:  ${grvt_pnl:+,.2f} ({grvt_count} fills)")
    print(f"GRVT Net Funding:     ${grvt_funding:+,.2f}")
    print(f"---------------------------------")
    print(f"TOTAL REALIZED PNL:   ${total_realized:+,.2f}")
    
    print(f"\nCURRENT TOTAL EQUITY: ${total_equity:,.2f}")
    print(f"IMPLIED DEPOSIT:      ${(total_equity - total_realized):,.2f}")

    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(final_tally())
