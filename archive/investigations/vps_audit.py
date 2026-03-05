import asyncio
import os
import json
from pprint import pprint
from dotenv import load_dotenv

# Ensure we use current dir for modules
import sys
sys.path.append(os.getcwd())

from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger

async def audit():
    load_dotenv()
    print("--- STARTING VPS DATA AUDIT ---")
    
    # 1. Inspect DB for History Error
    print("\n[1] DATABASE AUDIT")
    db = TradeLogger()
    trades = await db.get_trades(limit=5)
    print(f"Latest 5 Trades in DB:")
    for t in trades:
        print(f" ID: {t.get('id')} | Pair: {t.get('pair')} | Status: {t.get('status')} | Timestamp: {t.get('timestamp')} | Delta: {t.get('net_delta')}")
        # Check specifically for odd data in net_delta or other fields
        if t.get('net_delta') is None:
            print("  ⚠️ Found NULL net_delta!")

    # 2. Inspect GRVT Raw Position Data & History
    grvt_inst = "BERA_USDT_Perp"
    print(f"\n[2] GRVT RAW AUDIT (Instrument: {grvt_inst})")
    try:
        grvt_auth = GRVTAuth()
        await grvt_auth.login()
        grvt = GRVTClient(grvt_auth)
        
        ticker = await grvt.get_ticker(grvt_inst)
        mark = ticker['mark_price']
        index = ticker['index_price']
        premium = (mark - index) / index if index > 0 else 0
        print(f"GRVT Ticker: Mark={mark}, Index={index}, Instant_Premium={premium:.6f} ({premium*24*365*100:.2f}% APY)")
    except Exception as e:
        print(f"Error fetching GRVT ticker: {e}")
    
    from pysdk import grvt_raw_types as types
    g_raw = await grvt.raw_client.positions_v1(
        types.ApiPositionsRequest(sub_account_id=grvt_auth.account_id)
    )
    if hasattr(g_raw, "result") and g_raw.result:
        print(f"Found {len(g_raw.result)} positions on GRVT.")
        for p in g_raw.result:
            print(f"\n--- GRVT Position: {p.instrument} ---")
            pprint(p.__dict__)
    
    print("\nLatest 5 GRVT Trades (BERA-USDT-Perp):")
    try:
        g_trades = await grvt.raw_client.trade_history_v1(
            types.ApiTradeHistoryRequest(instrument="BERA_USDT_Perp", limit=5)
        )
        if hasattr(g_trades, "result") and g_trades.result:
            for t in g_trades.result:
                pprint(t.__dict__)
    except Exception as e:
        print(f"Error fetching GRVT trades: {e}")

    print("\nLatest 5 GRVT Funding Payments:")
    try:
        g_funding = await grvt.raw_client.funding_payment_history_v1(
            types.ApiFundingPaymentHistoryRequest(sub_account_id=grvt_auth.account_id, limit=20)
        )
        if hasattr(g_funding, "result") and g_funding.result:
            agg = {}
            for f in g_funding.result:
                inst = f.instrument
                amt = float(f.amount)
                agg[inst] = agg.get(inst, 0.0) + amt
            print(f"Aggregated GRVT Funding (Recent 20): {agg}")
    except Exception as e:
         print(f"Error fetching GRVT funding: {e}")

    # 3. Inspect Extended Raw Data
    print("\n[3] EXTENDED RAW AUDIT")
    ext_auth = ExtendedAuth()
    ext = ExtendedClient(ext_auth)
    
    # Get all markets to find the right symbol
    m_resp = await ext.sdk_client.markets_info.get_markets()
    all_markets = [m.name for m in m_resp.data] if m_resp.data else []
    print(f"Available Extended Markets: {all_markets}")
    
    bera_m = [m for m in all_markets if "BERA" in m]
    target_m = bera_m[0] if bera_m else (all_markets[0] if all_markets else None)
    
    if target_m:
        print(f"Auditing Extended Market: {target_m}")
        e_trades = await ext.sdk_client.account.get_trades(market_names=[target_m], limit=5)
        print(f"\nLatest 5 Extended Trades for {target_m}:")
        if e_trades.data:
            for t in e_trades.data:
                pprint(t.__dict__)
        
        e_pos_hist = await ext.sdk_client.account.get_positions_history(market_names=[target_m], limit=5)
        print(f"\nLatest 5 Extended Position History for {target_m}:")
        if e_pos_hist.data:
            for ph in e_pos_hist.data:
                pprint(ph.__dict__)
                if hasattr(ph, "realised_pnl_breakdown"):
                    print("  Breakdown:")
                    pprint(ph.realised_pnl_breakdown.__dict__)
    
    e_raw = await ext.sdk_client.account.get_positions()
    if e_raw.data:
        print(f"Found {len(e_raw.data)} active positions on Extended.")
        for p in e_raw.data:
            print(f"\n--- Extended Position: {p.market_symbol} ---")
            pprint(p.__dict__)
    else:
        print("No active positions on Extended.")

    # 4. Check Mark Price Consistency
    print("\n[4] MARK PRICE CHECK")
    if target_m:
        await ext._ensure_markets()
        market = ext.markets_dict.get(target_m)
        if market:
             print(f"EXT Ticker Mark Price for {target_m}: {market.market_stats.mark_price}")
             print(f"EXT Ticker Index Price for {target_m}: {market.market_stats.index_price}")

    print("\n--- AUDIT COMPLETE ---")
    await grvt.close()
    await ext.sdk_client.close_session()

if __name__ == "__main__":
    asyncio.run(audit())
