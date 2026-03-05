#!/usr/bin/env python3
"""
Comprehensive Deposit & Transfer Audit
Fetches all deposits and transfers from Jan 13 onwards to determine true starting balance.
"""

import asyncio
import sys
import logging
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pysdk import grvt_raw_types as types
from pysdk.grvt_raw_async import GrvtRawAsync
from pysdk.grvt_raw_base import GrvtApiConfig, GrvtEnv
from dnaf.auth.grvt import GRVTAuth
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

logger = logging.getLogger(__name__)


async def fetch_grvt_deposits_and_transfers():
    """Fetch all GRVT deposits and internal transfers."""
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
    
    print("=== GRVT DEPOSIT HISTORY ===")
    try:
        # Fetch deposit history
        resp = await client.deposit_history_v1(
            types.ApiDepositHistoryRequest(
                currency=[],  # All currencies
                start_time=str(jan_13_ns),
                limit=100,
            )
        )
        
        if isinstance(resp, types.ApiDepositHistoryResponse):
            print(f"Found {len(resp.result)} deposits:")
            total_deposits = 0.0
            for dep in resp.result:
                confirmed_ts = int(dep.confirmed_time) / 1e9
                confirmed_dt = datetime.fromtimestamp(confirmed_ts, tz=timezone.utc)
                amount = float(dep.num_tokens)
                total_deposits += amount
                print(f"  {confirmed_dt}: {dep.currency} {amount:.2f} (from {dep.from_address[:10]}...)")
            print(f"  TOTAL GRVT DEPOSITS: ${total_deposits:.2f}")
        else:
            print(f"  Error: {resp}")
    except Exception as e:
        print(f"  Error fetching deposits: {e}")
    
    print("\n=== GRVT TRANSFER HISTORY ===")
    try:
        # Fetch transfer history (internal transfers between main/sub accounts)
        resp = await client.transfer_history_v1(
            types.ApiTransferHistoryRequest(
                currency=[],  # All currencies
                start_time=str(jan_13_ns),
                limit=100,
            )
        )
        
        if isinstance(resp, types.ApiTransferHistoryResponse):
            print(f"Found {len(resp.result)} transfers:")
            total_in = 0.0
            total_out = 0.0
            for tr in resp.result:
                ts = int(tr.timestamp) / 1e9
                dt = datetime.fromtimestamp(ts, tz=timezone.utc)
                amount = float(tr.num_tokens)
                # Check if this is a transfer TO our trading account
                if tr.to_account_id == auth.account_id:
                    total_in += amount
                    print(f"  {dt}: IN {tr.currency} {amount:.2f}")
                else:
                    total_out += amount
                    print(f"  {dt}: OUT {tr.currency} {amount:.2f}")
            print(f"  TOTAL IN: ${total_in:.2f}, OUT: ${total_out:.2f}, NET: ${total_in - total_out:.2f}")
        else:
            print(f"  Error: {resp}")
    except Exception as e:
        print(f"  Error fetching transfers: {e}")
    
    await client.close()
    return total_deposits if 'total_deposits' in dir() else 0


async def fetch_ext_deposits():
    """Fetch Extended deposit/transfer history."""
    auth = ExtendedAuth()
    ext = ExtendedClient(auth)
    
    print("\n=== EXTENDED BALANCE & HISTORY ===")
    try:
        # Get current balance
        balance = await ext.get_balance()
        print(f"Current Balance: ${balance:.2f}")
        
        # Try to get transfer/deposit history from the SDK
        # The X10 SDK may have different methods for this
        if hasattr(ext.sdk_client, 'get_transfers'):
            transfers = await ext.sdk_client.get_transfers()
            print(f"Transfers: {transfers}")
        else:
            print("  (Extended SDK does not expose transfer history directly)")
        
    except Exception as e:
        print(f"  Error: {e}")
        import traceback
        traceback.print_exc()
    
    return balance if 'balance' in dir() else 0


async def main():
    print("=" * 60)
    print("COMPREHENSIVE DEPOSIT & TRANSFER AUDIT")
    print("Starting from: Jan 13, 2026 00:00:00 UTC")
    print("=" * 60)
    
    grvt_total = await fetch_grvt_deposits_and_transfers()
    ext_total = await fetch_ext_deposits()
    
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"GRVT Total Deposits: ${grvt_total:.2f}")
    print(f"EXT Total Deposits: ${ext_total:.2f}")
    print(f"GRAND TOTAL: ${grvt_total + ext_total:.2f}")


if __name__ == "__main__":
    asyncio.run(main())
