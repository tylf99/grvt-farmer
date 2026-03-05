
import asyncio
import os
import json
import logging
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth

# Set up logging to avoid config error
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("debug")

async def main():
    load_dotenv()
    auth = GRVTAuth()
    
    from pysdk.grvt_raw_async import GrvtRawAsync
    from pysdk.grvt_raw_base import GrvtApiConfig, GrvtEnv
    import pysdk.grvt_raw_types as types
    
    env = GrvtEnv.PROD
    config = GrvtApiConfig(
        env=env,
        trading_account_id=auth.account_id,
        private_key=auth.private_key,
        api_key=auth.api_key,
        logger=logger
    )
    raw_client = GrvtRawAsync(config)
    
    print("Fetching positions_v1 raw response...")
    resp = await raw_client.positions_v1(
        types.ApiPositionsRequest(sub_account_id=auth.account_id)
    )
    
    print("\nPositions result:")
    for p in resp.result:
        # Convert dataclass to dict
        p_dict = {k: v for k, v in p.__dict__.items()}
        print(json.dumps(p_dict, indent=2))
        
    print("\nFetching sub_account_summary_v1 raw response...")
    summ_resp = await raw_client.sub_account_summary_v1(
        types.ApiSubAccountSummaryRequest(sub_account_id=auth.account_id)
    )
    
    print("\nSummary result:")
    s = summ_resp.result
    s_dict = {k: v for k, v in s.__dict__.items()}
    # Filter out nested objects for clarity or convert them
    print(json.dumps(s_dict, indent=2, default=str))

if __name__ == "__main__":
    asyncio.run(main())
