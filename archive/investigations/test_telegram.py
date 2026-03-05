import asyncio
from dotenv import load_dotenv
from dnaf.alerts.telegram import TelegramAlerts

async def main():
    load_dotenv()
    t = TelegramAlerts()
    print("Testing Telegram connectivity...")
    ok, res = await t.send_message("📡 **DNAF Diagnostic**: Connectivity test from VPS successful.")
    if ok:
        print(f"✅ SUCCESS: {res}")
    else:
        print(f"❌ FAILED: {res}")

if __name__ == "__main__":
    asyncio.run(main())
