from pysdk.grvt_raw_base import GrvtApiConfig, GrvtEnv
from pysdk.grvt_raw_async import GrvtRawAsync

async def check():
    config = GrvtApiConfig(env=GrvtEnv.PROD, private_key="0x" + "1"*64)
    client = GrvtRawAsync(config)
    print(f"MD RPC: {client.md_rpc}")
    print(f"TRADES RPC: {client.trades_rpc}")

import asyncio
if __name__ == "__main__":
    asyncio.run(check())
