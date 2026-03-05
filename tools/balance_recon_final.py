#!/usr/bin/env python3
"""
Balance Reconciliation Audit
Pulls starting balances and deposits from Jan 14 onwards to calculate true PnL.
"""
import asyncio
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
    
    # 1. Get current balance
    print("\n1. CURRENT BALANCE:")
    grvt_balances = await client.get_balances()
    current_balance = 0.0
    for bal in grvt_balances:
        if bal.get('currency') == 'USDT':
            current_balance = float(bal.get('total', 0))
            print(f"   USDT: ${current_balance:.2f}")
    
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
        # to avoid enum parsing issues
        import json
        from pysdk.grvt_raw_base import GrvtEnv
        
        env = GrvtEnv.TESTNET if auth.env == "testnet" else GrvtEnv.PROD
        base_url = client.raw_client.td_rpc
        
        # Make request with proper auth
        session = client.raw_client._session
        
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
                if 'result' in data and data['result']:
                    for tr in data['result']:
                        ts = int(tr['timestamp']) / 1e9
                        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                        amount = float(tr['num_tokens'])
                        to_id = tr.get('to_account_id', '')
                        from_id = tr.get('from_account_id', '')
                        
                        if to_id == auth.account_id:
                            total_transfers_in += amount
                            print(f"   {dt}: IN {tr['currency']} {amount:.2f}")
                        else:
                            total_transfers_out += amount
                            print(f"   {dt}: OUT {tr['currency']} {amount:.2f}")
                    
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
    ext_balances = await client.get_balances()
    current_balance = 0.0
    for bal in ext_balances:
        if bal.get('currency') == 'USDT':
            current_balance = float(bal.get('total', 0))
            print(f"   USDT: ${current_balance:.2f}")
    
    # 2. Try to get transfer/deposit history
    print("\n2. TRANSFER/DEPOSIT HISTORY:")
    print("   (Extended SDK does not expose deposit history directly)")
    print("   Checking if there's a way to get historical deposits...")
    
    # Try to find any history methods
    try:
        # Check the SDK client for any history methods
        sdk = client.sdk_client
        
        # Log available methods
        methods = [m for m in dir(sdk) if not m.startswith('_')]
        history_methods = [m for m in methods if 'history' in m.lower() or 'transfer' in m.lower() or 'deposit' in m.lower()]
        if history_methods:
            print(f"   Found history methods: {history_methods}")
            for method in history_methods:
                try:
                    result = await getattr(sdk, method)()
                    print(f"   {method}: {result}")
                except Exception as e:
                    print(f"   {method}: {e}")
        else:
            print("   No history methods found in SDK")
        
    except Exception as e:
        print(f"   Error: {e}")
    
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
    # But we need to know PnL first
    
    print("To calculate true starting balance:")
    print("  Starting Balance = Current Balance - Net Inflows - PnL")
    print()
    print("If we use the CSV-calculated PnL (+$10.35):")
    starting_estimate = total_current - total_inflows - 10.35
    print(f"  Starting Balance = ${total_current:.2f} - ${total_inflows:.2f} - $10.35 = ${starting_estimate:.2f}")


if __name__ == "__main__":
    asyncio.run(main())