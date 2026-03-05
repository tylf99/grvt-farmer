import asyncio
import os
from dotenv import load_dotenv
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from datetime import datetime

async def bera_audit():
    load_dotenv()
    
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    
    print(f"🕵️ --- LATEST BERA TRADE AUDIT ---")
    
    try:
        # Fetch positions history for BERA
        resp = await e_client.sdk_client.account.get_positions_history(limit=50)
        
        latest_bera = None
        if resp.data:
            for p in resp.data:
                if "BERA" in getattr(p, 'market', ''):
                    latest_bera = p
                    break
        
        if not latest_bera:
            print("❌ No closed BERA trades found in recent history.")
            return

        # Extract details
        bd = getattr(latest_bera, 'realised_pnl_breakdown', None)
        trade_pnl = float(getattr(bd, 'trade_pnl', 0))
        funding = float(getattr(bd, 'funding_fees', 0))
        open_fee = float(getattr(bd, 'open_fees', 0))
        close_fee = float(getattr(bd, 'close_fees', 0))
        total_realized = float(getattr(latest_bera, 'realised_pnl', 0))
        
        ts_open = int(getattr(latest_bera, 'created_time', 0))
        ts_close = int(getattr(latest_bera, 'closed_time', 0))
        dt_open = datetime.fromtimestamp(ts_open / 1000).strftime('%Y-%m-%d %H:%M')
        dt_close = datetime.fromtimestamp(ts_close / 1000).strftime('%Y-%m-%d %H:%M')

        print(f"\n📈 Market:      {latest_bera.market}")
        print(f"🆔 Trade ID:    {latest_bera.id}")
        print(f"⏱️ Duration:    {dt_open} -> {dt_close}")
        print(f"📏 Size:        {latest_bera.size}")
        print("-" * 40)
        print(f"💰 Price PnL:   ${trade_pnl:>10.4f}")
        print(f"⚓ Funding:     ${funding:>10.4f}")
        print(f"⛽ Open Fee:    ${open_fee:>10.4f}")
        print(f"⛽ Close Fee:   ${close_fee:>10.4f}")
        print("-" * 40)
        print(f"🏁 NET REALIZED: ${total_realized:>10.4f}")
        
    except Exception as e:
        print(f"❌ Audit Error: {e}")

    await e_client.close()

if __name__ == "__main__":
    asyncio.run(bera_audit())
