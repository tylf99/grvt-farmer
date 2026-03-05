import httpx
import json

async def check_funding():
    url = 'https://market-data.grvt.io/lite/v1/live_funding_rate_comparison'
    async with httpx.AsyncClient() as client:
        response = await client.post(url, json={})
        data = response.json()
        items = data.get('e', [])
        # Find BTC
        btc = next((i for i in items if i['i'] == 'BTC_USDT_Perp'), None)
        print(json.dumps(btc, indent=2))

if __name__ == "__main__":
    import asyncio
    asyncio.run(check_funding())
