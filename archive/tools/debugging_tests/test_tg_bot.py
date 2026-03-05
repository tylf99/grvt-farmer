import asyncio
import httpx
import os
from dotenv import load_dotenv

# Load .env
load_dotenv(".env")

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

async def test_tg():
    print(f"--- Telegram Diagnostic ---")
    print(f"Token: {TOKEN[:5]}...{TOKEN[-5:] if TOKEN else 'None'}")
    print(f"Chat ID: {CHAT_ID}")
    
    if not TOKEN:
        print("❌ TOKEN MISSING")
        return

    async with httpx.AsyncClient() as client:
        # 1. Test Connectivity
        print("\n1. Testing connectivity to api.telegram.org...")
        try:
            resp = await client.get("https://api.telegram.org", timeout=5)
            print(f"✅ Reachable (Status: {resp.status_code})")
        except Exception as e:
            print(f"❌ Unreachable: {e}")
            return

        # 2. Test Token (getMe)
        print("\n2. Testing Token via getMe...")
        try:
            url = f"https://api.telegram.org/bot{TOKEN}/getMe"
            resp = await client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                print(f"✅ Token Valid! Bot Name: @{data['result']['username']}")
            else:
                print(f"❌ Token Invalid (Status: {resp.status_code}): {resp.text}")
        except Exception as e:
            print(f"❌ Error during getMe: {e}")

        # 3. Test Chat ID / Send Message
        if CHAT_ID:
            print(f"\n3. Testing Message to Chat ID {CHAT_ID}...")
            try:
                url = f"https://api.telegram.org/bot{TOKEN}/sendMessage"
                payload = {"chat_id": CHAT_ID, "text": "🤖 DNAF Diagnostic: Token and connectivity verified from VPS."}
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    print(f"✅ Message SENT successfully!")
                else:
                    print(f"❌ Failed to send message (Status: {resp.status_code}): {resp.text}")
            except Exception as e:
                print(f"❌ Error during sendMessage: {e}")

if __name__ == "__main__":
    asyncio.run(test_tg())
