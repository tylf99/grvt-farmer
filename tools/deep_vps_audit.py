import asyncio
import os
from dnaf.reports.pnl_report import PnLReportGenerator
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dotenv import load_dotenv

async def deep_audit_vps():
    load_dotenv()
    g = GRVTClient(GRVTAuth())
    e = ExtendedClient(ExtendedAuth())
    db = TradeLogger()
    
    r_gen = PnLReportGenerator(g, e, db)
    # Get the raw standardized items
    ext_positions = await r_gen._fetch_ext_positions_history(int(datetime(2026,1,13).timestamp()*1000))
    grvt_fills = await r_gen._fetch_grvt_fill_history(int(datetime(2026,1,13).timestamp()*1000))
    
    e_pnl = sum(i['pnl'] for i in ext_positions)
    g_pnl = sum(i['pnl'] for i in grvt_fills)
    
    print(f"--- DEEP AUDIT RESULTS ---")
    print(f"EXT Total Price PnL: ${e_pnl:+,.2f}")
    print(f"GRVT Total Price PnL: ${g_pnl:+,.2f}")
    print(f"Combined Price PnL:  ${(e_pnl + g_pnl):+,.2f}")
    
    funding = await r_gen._calculate_funding(int(datetime(2026,1,13).timestamp()*1000))
    print(f"GRVT Funding (Negated): ${funding:+,.2f}")
    
    print(f"\nGRAND TOTAL PNL: ${(e_pnl + g_pnl + funding):+,.2f}")

    await g.close()
    await e.close()

if __name__ == "__main__":
    from datetime import datetime
    asyncio.run(deep_audit_vps())
