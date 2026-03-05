import asyncio
from dnaf.alerts.telegram import TelegramAlerts

async def test_telegram():
    print("🧪 Testing Telegram Configuration...")
    tg = TelegramAlerts()
    
    if not tg.token or not tg.chat_id:
        print("❌ ERROR: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID missing from .env")
        return

    print(f"   Token: {tg.token[:10]}... (exists)")
    print(f"   Chat ID: {tg.chat_id}")
    
    print("\n   Sending test message...")
    success, result = await tg.send_message("🤖 *DNAF Connection Test*\nIf you see this, your Telegram is working!")
    
    if success:
        print("✅ SUCCESS! Check your Telegram app.")
    else:
        print(f"❌ FAILED: {result}")

if __name__ == "__main__":
    asyncio.run(test_telegram())
