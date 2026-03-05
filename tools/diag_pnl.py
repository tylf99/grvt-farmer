"""
Diagnostic script to verify PnLReportGenerator output on the VPS.
"""
import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dnaf.reports.pnl_report import PnLReportGenerator
from dotenv import load_dotenv

async def verify_pnl_output():
    load_dotenv()
    
    g_auth = GRVTAuth()
    g_client = GRVTClient(g_auth)
    e_auth = ExtendedAuth()
    e_client = ExtendedClient(e_auth)
    db = TradeLogger()
    
    print(f"🔍 --- DIAGNOSING PNL REPORT GENERATOR ---")
    
    try:
        generator = PnLReportGenerator(g_client, e_client, db)
        report = await generator.generate_report(since_date="2026-01-14")
        
        print(f"\n📊 Report Results:")
        print(f"  Grand Total:   ${report['grand_total']:+,.2f}")
        print(f"  Net Funding:   ${report['grvt_funding']:+.2f}")
        print(f"  Price PnL:     ${report['price_pnl']:+,.2f}")
        print(f"  Carryover:     ${report['carryover']:+.2f}")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
    
    await g_client.close()
    await e_client.close()

if __name__ == "__main__":
    asyncio.run(verify_pnl_output())
