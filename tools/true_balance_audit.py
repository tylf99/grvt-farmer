#!/usr/bin/env python3
"""
Correct Balance Reconciliation - Fixed transfer direction logic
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


async def get_grvt_full_history():
    """Get GRVT full transfer history with correct direction logic."""
    load_dotenv()
    auth = GRVTAuth()
    client = GRVTClient(auth)
    
    print("=" * 70)
    print("GRVT COMPLETE TRANSFER HISTORY (CORRECTED)")
    print("=" * 70)
    
    # 1. Get current balance
    print("\n1. CURRENT BALANCE:")
    grvt_summary = await client.get_account_summary()
    current_balance = float(grvt_summary.get('total_equity', 0))
    print(f"   Total Equity: ${current_balance:.2f}")
    print(f"   Account ID: {auth.account_id}")
    
    # 2. Get ALL transfer history
    print("\n2. ALL TRANSFER HISTORY:")
    total_in = 0.0
    total_out = 0.0
    transfers = []
    
    try:
        session = client.raw_client._session
        base_url = client.raw_client.td_rpc
        
        payload = {
            "currency": [],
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
                        ts = int(tr.get('event_time', 0)) / 1e9
                        dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                        amount = float(tr.get('num_tokens', 0))
                        to_id = tr.get('to_account_id', '')
                        from_id = tr.get('from_account_id', '')
                        transfer_type = tr.get('transfer_type', '')
                        
                        # CORRECTED LOGIC:
                        # NON_NATIVE_BRIDGE_DEPOSIT = deposit coming IN
                        # TRADING_DEPOSIT_YIELD_INCENTIVE = yield reward coming IN
                        # If to_id matches our account, it's IN
                        # If from_id matches our account, it's OUT
                        
                        # Check if the hex account ID matches
                        # The auth.account_id might be in decimal, need to convert
                        account_id_hex = hex(int(auth.account_id)) if auth.account_id.isdigit() else auth.account_id
                        
                        # For now, use transfer_type to determine direction
                        if 'DEPOSIT' in transfer_type or 'INCENTIVE' in transfer_type:
                            direction = 'IN'
                            total_in += amount
                        elif to_id == str(auth.account_id) or to_id == account_id_hex:
                            direction = 'IN'
                            total_in += amount
                        else:
                            direction = 'OUT'
                            total_out += amount
                        
                        transfers.append({
                            'dt': dt,
                            'amount': amount,
                            'to_id': to_id,
                            'from_id': from_id,
                            'type': transfer_type,
                            'direction': direction,
                        })
                    
                    # Sort by date
                    transfers.sort(key=lambda x: x['dt'])
                    
                    print(f"   Found {len(transfers)} transfers:")
                    for tr in transfers:
                        print(f"   {tr['dt']}: {tr['direction']:3s} USDT ${tr['amount']:>8.2f} ({tr['type']})")
                    
                    print(f"\n   TOTAL IN: ${total_in:.2f}, OUT: ${total_out:.2f}")
                else:
                    print("   No transfers found")
            else:
                text = await resp.text()
                print(f"   HTTP Error {resp.status}: {text}")
    except Exception as e:
        print(f"   Error: {e}")
        import traceback
        traceback.print_exc()
    
    # 3. Get deposit history (all time)
    print("\n3. ALL DEPOSIT HISTORY:")
    total_deposits = 0.0
    try:
        resp = await client.raw_client.deposit_history_v1(
            types.ApiDepositHistoryRequest(
                currency=[],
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
    
    await client.close()
    
    return {
        'current_balance': current_balance,
        'deposits': total_deposits,
        'transfers_in': total_in,
        'transfers_out': total_out,
        'transfers': transfers,
    }


async def get_ext_full_history():
    """Get Extended balance and any available history."""
    load_dotenv()
    auth = ExtendedAuth()
    client = ExtendedClient(auth)
    
    print("\n" + "=" * 70)
    print("EXTENDED BALANCE")
    print("=" * 70)
    
    # 1. Get current balance
    print("\n1. CURRENT BALANCE:")
    ext_balance = await client.get_balances()
    current_balance = float(ext_balance.get('total_equity', 0))
    print(f"   Total Equity: ${current_balance:.2f}")
    
    await client.close()
    
    return {
        'current_balance': current_balance,
    }


async def main():
    print("=" * 70)
    print("CORRECTED BALANCE RECONCILIATION")
    print("=" * 70)
    
    grvt_data = await get_grvt_full_history()
    ext_data = await get_ext_full_history()
    
    print("\n" + "=" * 70)
    print("FINAL RECONCILIATION")
    print("=" * 70)
    
    total_current = grvt_data['current_balance'] + ext_data['current_balance']
    net_transfers = grvt_data['transfers_in'] - grvt_data['transfers_out']
    
    print(f"\nCURRENT BALANCES:")
    print(f"  GRVT:  ${grvt_data['current_balance']:.2f}")
    print(f"  EXT:   ${ext_data['current_balance']:.2f}")
    print(f"  TOTAL: ${total_current:.2f}")
    
    print(f"\nGRVT TRANSFERS (CORRECTED):")
    print(f"  IN:     ${grvt_data['transfers_in']:.2f}")
    print(f"  OUT:    ${grvt_data['transfers_out']:.2f}")
    print(f"  NET:    ${net_transfers:.2f}")
    
    print(f"\nGRVT DEPOSITS:")
    print(f"  TOTAL:  ${grvt_data['deposits']:.2f}")
    
    # The formula:
    # Current = Starting + Net_Transfers + Deposits + PnL
    # Starting = Current - Net_Transfers - Deposits - PnL
    
    print("\n" + "=" * 70)
    print("PnL CALCULATION")
    print("=" * 70)
    
    # If we assume the CSV PnL is correct (+$10.35)
    csv_pnl = 10.35
    starting_balance = total_current - net_transfers - grvt_data['deposits'] - csv_pnl
    
    print(f"\nUsing CSV PnL of +${csv_pnl:.2f}:")
    print(f"  Starting Balance = Current - Net Transfers - Deposits - PnL")
    print(f"  Starting Balance = ${total_current:.2f} - ${net_transfers:.2f} - ${grvt_data['deposits']:.2f} - ${csv_pnl:.2f}")
    print(f"  Starting Balance = ${starting_balance:.2f}")
    
    # Alternatively, if we know the starting balance
    print(f"\nIf starting balance was ~$2,524:")
    expected_starting = 2524
    implied_pnl = total_current - net_transfers - grvt_data['deposits'] - expected_starting
    print(f"  Implied PnL = Current - Net Transfers - Deposits - Starting")
    print(f"  Implied PnL = ${total_current:.2f} - ${net_transfers:.2f} - ${grvt_data['deposits']:.2f} - ${expected_starting:.2f}")
    print(f"  Implied PnL = ${implied_pnl:.2f}")
    
    print(f"\nDISCREPANCY:")
    print(f"  CSV PnL - Implied PnL = ${csv_pnl - implied_pnl:.2f}")


if __name__ == "__main__":
    asyncio.run(main())