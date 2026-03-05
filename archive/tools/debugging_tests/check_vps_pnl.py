import asyncio
import os
from dnaf.reports.pnl_report import PnLReportGenerator
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dotenv import load_dotenv

async def run_vps_pnl():
    load_dotenv()
    g = GRVTClient(GRVTAuth())
    e = ExtendedClient(ExtendedAuth())
    db = TradeLogger()
    
    r_gen = PnLReportGenerator(g, e, db)
    report = await r_gen.generate_report()
    
    print("--- RAW VPS PNL OUTPUT ---")
    print(f"Grand Total: {report.get('grand_total')}")
    print(f"Price PnL:   {report.get('price_pnl')}")
    print(f"Funding:     {report.get('grvt_funding')}")
    print(f"Volume:      {report.get('grand_total_vol')}")
    
    # Let's see some groups
    if report.get('groups'):
        print("\n--- SAMPLE GROUPS ---")
        for g_item in report['groups'][:5]:
            print(f"{g_item['date']} | {g_item['asset']} | Net: {g_item['net_pnl']} | GRVT: {g_item['platforms'].get('GRVT')} | EXT: {g_item['platforms'].get('EXT')}")

    await g.close()
    await e.close()

if __name__ == "__main__":
    asyncio.run(run_vps_pnl())
