import asyncio
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.auth.extended import ExtendedAuth

async def check_vault():
    auth = ExtendedAuth()
    print(f"🔍 Current config vault: {auth.vault_id}")
    
    client = ExtendedClient(auth)
    
    print("\n📦 Fetching Account info from Extended...")
    try:
        # get_accounts() usually returns a list of AccountModel
        resp = await client.sdk_client.account.get_accounts()
        if resp and resp.data:
            for acc in resp.data:
                print(f"--- Account Found ---")
                print(f"ID: {acc.id}")
                print(f"Status: {acc.status}")
                print(f"L2 Vault (CRITICAL): {acc.l2_vault}")
                print(f"L2 Key: {acc.l2_key}")
                
                if str(acc.l2_vault) != str(auth.vault_id):
                    print(f"\n🚨 MISMATCH DETECTED!")
                    print(f"   Your .env says {auth.vault_id}, but the exchange says {acc.l2_vault}.")
                    print(f"   The 'Invalid StarkEx signature' error is caused by this mismatch.")
                else:
                    print(f"\n✅ Vault ID matches exchange.")
        else:
             print("❌ No accounts found. Check your API key.")
             
    except Exception as e:
        print(f"❌ Error fetching accounts: {e}")

    await client.sdk_client.close()

if __name__ == "__main__":
    asyncio.run(check_vault())
