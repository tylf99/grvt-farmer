#!/usr/bin/env python3
"""
Balance Reconciliation Audit - Fixed Version
Pulls starting balances and deposits from Jan 14 onwards to calculate true PnL.
"""
import asyncio
import json
from datetime import datetime, timezone
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types


async def get_grvt_history():
    """Get GRVT balance history including deposits and transfers."""
    load_dotenv()
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    # Jan 13, 2026 00:00:00 UTC in nanoseconds
    jan_13_ns = int(datetime(2026, 1, 13, 0, 0, 0, tzinfo=timezone.utc).timestamp() * 1e9)
    
    print("=" * 70)
    print("GRVT BALANCE & TRANSFER HISTORY")
    print("=" * 70)
    
    # 1. Get current balance from account summary
    print("\n1. CURRENT BALANCE:")
    grvt_summary = await client.get_account_summary()
    current_balance = float(grvt_summary.get('total_equity', 0))
    print(f"   Total Equity: ${current_balance:.2f}")
    print(f"   Available: ${float(grvt_summary.get('available_balance', 0)):.2f}")
    
    # 2. Get deposit history
    print("\n2. DEPOSIT HISTORY (from Jan 13):")
    total_deposits = 0.0
    try:
        resp = await client.raw_client.deposit_history_v1(
            types.ApiDepositHistoryRequest(
                currency=[],
                start_time=str(jan_13_ns),
                limit=100,
            )
        )
        
        if isinstance(resp, types.ApiDepositHistoryResponse):
            if not resp.result:
                print("   No deposits found")
            else:
                for dep in resp.result:
                    confirmed_ts = int(dep.confirmed_time) / 1e9
                    confirmed_dt = datetime.fromtimestamp(confirmed_ts, tz=timezone.utc)
                    amount = float(dep.num_tokens)
                    total_deposits += amount
                    print(f"   {confirmed_dt}: {dep.currency} {amount:.2f}")
                print(f"   TOTAL DEPOSITS: ${total_deposits:.2f}")
        else:
            print(f"   Response: {resp}")
    except Exception as e:
        print(f"   Error: {e}")
    
    # 3. Get transfer history (internal transfers between main/sub accounts)
    print("\n3. TRANSFER HISTORY (from Jan 13):")
    total_transfers_in = 0.0
    total_transfers_out = 0.0
    try:
        # Use the raw client's session to make direct HTTP request
        session = client.raw_client._session
        base_url = client.raw_client.td_rpc
        
        payload = {
            "currency": [],
            "start_time": str(jan_13_ns),
            "limit": 100,
        }
        
        async with session.post(
            f"{base_url}/full/v1/transfer_history",
            json=payload,
        ) as resp:
            if resp.status == 200:
                data = await resp.json()
                print(f"   Raw response: {json.dumps(data, indent=2, default=str)[:500]}...")
                
                if 'result' in data and data['result']:
                    for tr in data['result']:
                        # Print the keys to understand the structure
                        if not total_transfers_in and not total_transfers_out:
                            print(f"   Transfer keys: {list(tr.keys())}")
                        
                        # Try different timestamp field names
                        ts = None
                        for key in ['timestamp', 'time', 'created_at', 'event_time']:
                            if key in tr:
                                ts = int(tr[key]) / 1e9
                                break
                        
                        if ts:
                            dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                        else:
                            dt = "Unknown"
                        
                        amount = float(tr.get('num_tokens', 0))
                        to_id = tr.get('to_account_id', '')
                        from_id = tr.get('from_account_id', '')
                        
                        if to_id == auth.account_id:
                            total_transfers_in += amount
                            print(f"   {dt}: IN {tr.get('currency', '?')} {amount:.2f}")
                        else:
                            total_transfers_out += amount
                            print(f"   {dt}: OUT {tr.get('currency', '?')} {amount:.2f}")
                    
                    print(f"   TOTAL IN: ${total_transfers_in:.2f}, OUT: ${total_transfers_out:.2f}")
                else:
                    print("   No transfers found")
            else:
                text = await resp.text()
                print(f"   HTTP Error {resp.status}: {text}")
    except Exception as e:
        print(f"   Error: {e}")
        import traceback
        traceback.print_exc()
    
    await client.close()
    
    return {
        'current_balance': current_balance,
        'deposits': total_deposits,
        'transfers_in': total_transfers_in,
        'transfers_out': total_transfers_out,
    }


async def get_ext_history():
    """Get Extended balance history."""
    load_dotenv()
    auth = ExtendedAuth()
    client = ExtendedClient(auth)
    
    print("\n" + "=" * 70)
    print("EXTENDED BALANCE HISTORY")
    print("=" * 70)
    
    # 1. Get current balance
    print("\n1. CURRENT BALANCE:")
    ext_balance = await client.get_balances()
    current_balance = float(ext_balance.get('total_equity', 0))
    print(f"   Total Equity: ${current_balance:.2f}")
    print(f"   Available: {ext_balance.get('data', {}).get('available_for_trade', 'N/A')}")
    
    # 2. Try to get transfer/deposit history
    print("\n2. TRANSFER/DEPOSIT HISTORY:")
    print("   (Extended SDK does not expose deposit history directly)")
    
    await client.close()
    
    return {
        'current_balance': current_balance,
        'deposits': 0,  # Unknown
        'transfers': 0,
    }


async def main():
    print("=" * 70)
    print("BALANCE RECONCILIATION AUDIT")
    print("Fetching starting balances and deposits from Jan 14 onwards")
    print("=" * 70)
    
    grvt_data = await get_grvt_history()
    ext_data = await get_ext_history()
    
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    
    total_current = grvt_data['current_balance'] + ext_data['current_balance']
    net_transfers = grvt_data['transfers_in'] - grvt_data['transfers_out']
    total_inflows = grvt_data['deposits'] + net_transfers
    
    print(f"GRVT Current Balance:  ${grvt_data['current_balance']:.2f}")
    print(f"EXT Current Balance:   ${ext_data['current_balance']:.2f}")
    print(f"TOTAL Current:         ${total_current:.2f}")
    print()
    print(f"GRVT Deposits:         ${grvt_data['deposits']:.2f}")
    print(f"GRVT Transfers In:     ${grvt_data['transfers_in']:.2f}")
    print(f"GRVT Transfers Out:    ${grvt_data['transfers_out']:.2f}")
    print(f"GRVT Net Transfers:    ${net_transfers:.2f}")
    print(f"TOTAL Inflows:         ${total_inflows:.2f}")
    print()
    
    # Calculate starting balance
    # Current = Starting + Inflows + PnL
    # Starting = Current - Inflows - PnL
    
    print("To calculate true starting balance:")
    print("  Starting Balance = Current Balance - Net Inflows - PnL")
    print()
    print("If we use the CSV-calculated PnL (+$10.35):")
    starting_estimate = total_current - total_inflows - 10.35
    print(f"  Starting Balance = ${total_current:.2f} - ${total_inflows:.2f} - $10.35 = ${starting_estimate:.2f}")


if __name__ == "__main__":
    asyncio.run(main())