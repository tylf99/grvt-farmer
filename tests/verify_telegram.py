import asyncio
from dnaf.alerts.telegram import TelegramAlerts

async def test_telegram():
    alerts = TelegramAlerts()
    print("Sending test message...")
    res = await alerts.send_message("🧪 *DNAF System Test*\\nConnectivity: ✅ OK")
    if res:
        print("Success!")
    else:
        print("Failed. Check your .env credentials.")

if __name__ == "__main__":
    asyncio.run(test_telegram())
