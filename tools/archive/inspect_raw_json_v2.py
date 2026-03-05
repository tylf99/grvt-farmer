
import asyncio
import os
import json
import logging
from dotenv import load_dotenv
from dnaf.auth.grvt import GRVTAuth

async def main():
    load_dotenv()
    auth = GRVTAuth()
    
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
    
    # In order to see the raw text, we need to monkeypatch or intercept
    # the raw_client._session.post calls.
    # Or just use the session directly.
    
    # Let's perform a call to get headers/cookies
    await raw_client.sub_account_summary_v1({"sub_account_id": auth.account_id})
    
    url = "https://trades.grvt.io/full/v1/positions"
    payload = {"sub_account_id": auth.account_id}
    
    print(f"Requesting {url} with aiohttp to see raw JSON...")
    
    async with raw_client._session.post(url, json=payload) as resp:
        print(f"Status: {resp.status}")
        text = await resp.text()
        print("Raw JSON Response:")
        try:
            data = json.loads(text)
            print(json.dumps(data, indent=2))
        except:
            print(text)

if __name__ == "__main__":
    asyncio.run(main())
