import asyncio
import logging
import json
from dnaf.config import settings
from dnaf.auth.grvt import GRVTAuth
from pysdk.grvt_raw_base import GrvtApiConfig, GrvtEnv
from pysdk.grvt_raw_async import GrvtRawAsync

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(message)s')

async def run_account_probe():
    print(f"\n🕵️‍♀️ PROBING SUB-ACCOUNTS (ENV: {settings.ENV})")
    print("==================================================")
    
    # Initialize with default auth/config
    auth = GRVTAuth(
        api_key=settings.grvt_active_api_key,
        account_id=settings.grvt_active_subaccount,
        env=settings.ENV
    )
    
    env = GrvtEnv.TESTNET if settings.ENV == "testnet" else GrvtEnv.PROD
    config = GrvtApiConfig(
        env=env,
        trading_account_id=settings.grvt_active_subaccount,
        private_key=settings.grvt_active_pk,
        api_key=settings.grvt_active_api_key,
        logger=logging.getLogger("PROBE")
    )
    
    raw = GrvtRawAsync(config)
    
    # 1. Inspect Token / API Key Info (if possible)
    # The best way to find other accounts is via the /sub_accounts endpoint if it exists
    # Or by brute forcing known IDs, but better to check if we can list them.
    # checking pysdk methods...
    
    # It seems there isn't a direct "list_all_subaccounts" in the raw client easily accessible 
    # without a parent account login.
    # However, we can try to guess or just report the CURRENT one being used.
    
    print(f"Current Configured Sub-Account: {settings.grvt_active_subaccount}")
    
    # Try to get summary for current
    try:
        from pysdk import grvt_raw_types as types
        resp = await raw.sub_account_summary_v1(
            types.ApiSubAccountSummaryRequest(sub_account_id=settings.grvt_active_subaccount)
        )
        if hasattr(resp, 'result'):
            print(f"  > Status: ACTIVE (ID: {settings.grvt_active_subaccount})")
            print(f"    Equity: {resp.result.equity_usd}")
        else:
            print(f"  > Status: FAILED TO FETCH ({resp})")
    except Exception as e:
        print(f"  > Error: {e}")
        
    print("\nNOTE: If you have other sub-accounts, they are not automatically discoverable via this API key")
    print("unless I have their IDs. Please start the Main Account Probe if you want to find them.")
    
    # Since we can't easily list *others* without Main Account credentials (which we might not have in env),
    # I will rely on the user or try to deduce if the ID "0" (often main) works.
    
    potential_ids = [0, 1, 2] 
    # Actually GRVT IDs are long integers, not 0,1,2.
    
    await raw.close()
    print("==================================================")

if __name__ == "__main__":
    asyncio.run(run_account_probe())
