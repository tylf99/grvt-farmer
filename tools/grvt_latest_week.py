import asyncio
import os
from datetime import datetime, timezone, timedelta
from dotenv import load_dotenv
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient

async def fetch_week(env):
    auth = GRVTAuth(env=env)
    g_client = GRVTClient(auth)
    
    # Target week: Feb 18 - Feb 24 (UTC)
    start_dt = datetime(2026, 2, 18, tzinfo=timezone.utc)
    end_dt = datetime(2026, 2, 24, 23, 59, 59, tzinfo=timezone.utc)
    start_ts = int(start_dt.timestamp() * 1000)
    end_ts = int(end_dt.timestamp() * 1000)
    start_ns = str(start_ts * 1000000)

    print(f"\n--- {env.upper()} (Feb 18 - Feb 24) ---")
    vol = pnl = fund = fees = 0.0

    # 1. GRVT Fills
    cursor = None
    fills = []
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/fill_history"
        body = {"sub_account_id": g_client.auth.account_id, "limit": 1000, "start_time": start_ns, "cursor": cursor}
        resp = await g_client.raw_client._post(True, path, body)
        res = resp.get("result", [])
        if not res: break
        fills.extend(res)
        if len(res) < 1000: break
        cursor = resp.get("cursor")
        if not cursor: break

    for f in fills:
        ts_ns = int(f["event_time"])
        ts_ms = ts_ns // 1000000
        if start_ts <= ts_ms <= end_ts:
            vol += float(f["size"]) * float(f["price"])
            pnl += float(f.get("realized_pnl", 0) or 0)
            fees += abs(float(f.get("fee", 0) or 0))

    # 2. GRVT Funding
    cursor = None
    fundings = []
    while True:
        path = g_client.raw_client.td_rpc + "/full/v1/funding_payment_history"
        body = {"sub_account_id": g_client.auth.account_id, "limit": 1000, "start_time": start_ns, "cursor": cursor}
        resp = await g_client.raw_client._post(True, path, body)
        res = resp.get("result", [])
        if not res: break
        fundings.extend(res)
        if len(res) < 1000: break
        cursor = resp.get("cursor")
        if not cursor: break

    for item in fundings:
        ts_ns = int(item["event_time"])
        ts_ms = ts_ns // 1000000
        if start_ts <= ts_ms <= end_ts:
            # negative amount = profit
            fund -= float(item.get("amount", 0) or 0)

    print(f"Fills: {len(fills)}, Funding Events: {len(fundings)}")
    print(f"Vol: ${vol:,.2f} | PnL: ${pnl:+.2f} | Funding: ${fund:+.2f} | Fees: ${fees:.2f}")
    
    total_pnl = pnl + fund - fees
    cost = -total_pnl
    print(f"Total Net PnL: ${total_pnl:+.2f} | Net Cost: ${cost:+.2f}")
    
    await g_client.close()
    return vol, pnl, fund, fees

async def main():
    load_dotenv()
    t_v, t_p, t_f, t_fee = await fetch_week("testnet")
    m_v, m_p, m_f, m_fee = await fetch_week("mainnet")
    
    c_vol = t_v + m_v
    c_pnl = t_p + m_p
    c_fund = t_f + m_f
    c_fees = t_fee + m_fee
    combined_net = c_pnl + c_fund - c_fees
    
    print(f"\n==== COMBINED GRVT (TESTNET + MAINNET) ====")
    print(f"Volume: ${c_vol:,.2f} | Realized PnL: ${c_pnl:+.2f} | Net Funding: ${c_fund:+.2f} | Net Fees: ${c_fees:.2f}")
    print(f"Combined Net PnL: **${combined_net:+.2f}**")
    print(f"Net Cost: **${-combined_net:+.2f}**")

if __name__ == "__main__":
    asyncio.run(main())
