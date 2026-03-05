#!/usr/bin/env python3
"""
Balance Reconciliation Audit
Pulls starting balances and deposits from Jan 14 onwards to calculate true PnL.
"""

import asyncio
import sys
import logging
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pysdk import grvt_raw_types as types
from pysdk.grvt_raw_async import GrvtRawAsync
from pysdk.grvt_raw_base import GrvtApiConfig, GrvtEnv
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

logger = logging.getLogger(__name__)


async def get_grvt_balance_history():
    """Get GRVT balance history including deposits and transfers."""
    auth = GRVTAuth()
    env = GrvtEnv.TESTNET if auth.env == "testnet" else GrvtEnv.PROD
    config = GrvtApiConfig(
        env=env,
        trading_account_id=auth.account_id,
        private_key=auth.private_key,
        api_key=auth.api_key,
        logger=logger,
    )
    client = GrvtRawAsync(config)
    
    # Jan 13, 2026 00:00:00 UTC in nanoseconds
    jan_13_ns = int(datetime(2026, 1, 13, 0, 0, 0, tzinfo=timezone.utc).timestamp() * 1e9)
    jan_14_ns = int(datetime(2026, 1, 14, 0, 0, 0, tzinfo=timezone.utc).timestamp() * 1e9)
    
    print("=" * 70)
    print("GRVT BALANCE HISTORY")
    print("=" * 70)
    
    # 1. Get current balance
    print("\n1. CURRENT BALANCE:")
    try:
        resp = await client.account_summary_v1(
            types.ApiAccountSummaryRequest()
        )
        if isinstance(resp, types.ApiAccountSummaryResponse):
            for bal in resp.result.balances:
                if bal.currency == "USDT":
                    print(f"   USDT: {bal.total}")
                    current_balance = float(bal.total)
    except Exception as e:
        print(f"   Error: {e}")
        current_balance = 0
    
    # 2. Get deposit history
    print("\n2. DEPOSIT HISTORY (from Jan 13):")
    total_deposits = 0.0
    try:
        resp = await client.deposit_history_v1(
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
        # Use raw HTTP to avoid enum parsing issues
        import aiohttp
        async with aiohttp.ClientSession() as session:
            # Get the API endpoint
            base_url = "https://trading-api.grvt.io" if env == GrvtEnv.PROD else "https://trading-api.testnet.grvt.io"
            headers = {
                "X-API-KEY": auth.api_key,
                "Content-Type": "application/json",
            }
            
            # Fetch transfer history
            payload = {
                "currency": [],
                "start_time": str(jan_13_ns),
                "limit": 100,
            }
            
            async with session.post(
                f"{base_url}/full/v1/transfer_history",
                json=payload,
                headers=headers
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
                    print(f"   HTTP Error: {resp.status}")
                    text = await resp.text()
                    print(f"   {text}")
    except Exception as e:
        print(f"   Error: {e}")
        import traceback
        traceback.print_exc()
    
    # 4. Calculate starting balance
    print("\n4. BALANCE RECONCILIATION:")
    net_transfers = total_transfers_in - total_transfers_out
    total_inflows = total_deposits + net_transfers
    print(f"   Current Balance:    ${current_balance:.2f}")
    print(f"   Total Deposits:     ${total_deposits:.2f}")
    print(f"   Net Transfers:      ${net_transfers:.2f}")
    print(f"   Total Inflows:      ${total_inflows:.2f}")
    
    # Starting balance = Current - Inflows - PnL
    # But we don't know PnL yet, so we'll calculate it from trades
    # For now, just report what we found
    
    await client._session.close()
    
    return {
        'current_balance': current_balance,
        'deposits': total_deposits,
        'transfers_in': total_transfers_in,
        'transfers_out': total_transfers_out,
        'net_inflows': total_inflows,
    }


async def get_ext_balance_history():
    """Get Extended balance history."""
    auth = ExtendedAuth()
    ext = ExtendedClient(auth)
    
    print("\n" + "=" * 70)
    print("EXTENDED BALANCE HISTORY")
    print("=" * 70)
    
    # 1. Get current balance
    print("\n1. CURRENT BALANCE:")
    try:
        balance = await ext.get_balance()
        print(f"   USDT: ${balance:.2f}")
        current_balance = balance
    except Exception as e:
        print(f"   Error: {e}")
        current_balance = 0
    
    # 2. Try to get transfer/deposit history
    print("\n2. TRANSFER/DEPOSIT HISTORY:")
    try:
        # Check if SDK has any history methods
        sdk = ext.sdk_client
        
        # Try to get account info
        if hasattr(sdk, 'get_account_info'):
            info = await sdk.get_account_info()
            print(f"   Account Info: {info}")
        
        # Try to get collateral history
        if hasattr(sdk, 'get_collateral_history'):
            history = await sdk.get_collateral_history()
            print(f"   Collateral History: {history}")
        
        # Check the HTTP client
        if hasattr(sdk, '_http_client'):
            http = sdk._http_client
            # Try to get transfers
            try:
                async with http._session.get(
                    f"{ext.base_url}/v1/transfers",
                    headers={"X-API-KEY": auth.api_key}
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        print(f"   Transfers: {data}")
                    else:
                        print(f"   No transfer endpoint: {resp.status}")
            except Exception as e:
                print(f"   Transfer endpoint error: {e}")
        
        print("   (Extended SDK does not expose deposit history directly)")
        
    except Exception as e:
        print(f"   Error: {e}")
        import traceback
        traceback.print_exc()
    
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
    
    grvt_data = await get_grvt_balance_history()
    ext_data = await get_ext_balance_history()
    
    print("\n" + "=" * 70)
    print("SUMMARY")
    print("=" * 70)
    print(f"GRVT Current Balance:  ${grvt_data['current_balance']:.2f}")
    print(f"EXT Current Balance:   ${ext_data['current_balance']:.2f}")
    print(f"TOTAL Current:         ${grvt_data['current_balance'] + ext_data['current_balance']:.2f}")
    print()
    print(f"GRVT Deposits:         ${grvt_data['deposits']:.2f}")
    print(f"GRVT Net Transfers:    ${grvt_data['transfers_in'] - grvt_data['transfers_out']:.2f}")
    print()
    print("NOTE: To calculate true PnL, we need:")
    print("  Starting Balance (Jan 14) + Deposits - Withdrawals = Current Balance + PnL")
    print("  PnL = Current Balance - Starting Balance - Net Deposits")


if __name__ == "__main__":
    asyncio.run(main())
