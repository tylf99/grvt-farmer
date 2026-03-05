
import asyncio
import os
import json
import httpx
import logging
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth

async def main():
    load_dotenv()
    auth = GRVTAuth()
    
    # We'll use hitting the API directly to see the raw JSON
    # Need to get session cookies first by logging in or hitting a cheap endpoint with auth headers.
    # Actually, let's use the SDK's internal session if possible.
    
    from pysdk.grvt_raw_async import GrvtRawAsync
    from pysdk.grvt_raw_base import GrvtApiConfig, GrvtEnv
    
    env = GrvtEnv.PROD
    config = GrvtApiConfig(
        env=env,
        trading_account_id=auth.account_id,
        private_key=auth.private_key,
        api_key=auth.api_key,
        logger=logging.getLogger("pysdk")
    )
    raw_client = GrvtRawAsync(config)
    
    # Force an initial request to populate cookies/headers
    await raw_client.sub_account_summary_v1({"sub_account_id": auth.account_id})
    
    # Now use the raw_client._session to hit the endpoint and get text
    # url = raw_client._config.api_url + "/full/v1/positions"
    # Actually, let's look at grvt_raw_async.py to see the exact URL construction.
    
    base_url = "https://trades.grvt.io" # Standard trade URL for PROD
    url = f"{base_url}/full/v1/positions"
    
    payload = {"sub_account_id": auth.account_id}
    
    print(f"Requesting {url} with manual httpx to see raw JSON...")
    
    # The SDK uses its own session which handles signing/headers.
    # We can try to replicate it or just use the SDK and intercept.
    
    headers = raw_client._session.headers.copy()
    cookies = raw_client._session.cookie_jar.filter_cookies(url)
    
    async with httpx.AsyncClient(headers=headers, cookies=cookies) as client:
        resp = await client.post(url, json=payload)
        print(f"Status: {resp.status_code}")
        print("Raw JSON Response:")
        try:
            data = resp.json()
            # print it all
            print(json.dumps(data, indent=2))
        except:
            print(resp.text)

if __name__ == "__main__":
    asyncio.run(main())
