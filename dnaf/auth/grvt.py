from typing import Optional
import httpx
from eth_account import Account
from eth_account.messages import encode_typed_data
from dnaf.config import settings

class GRVTAuth:
    def __init__(self, api_key: Optional[str] = None, private_key: Optional[str] = None, account_id: Optional[str] = None, env: Optional[str] = None):
        self.env = env or settings.ENV
        
        # Select defaults based on ACTUAL env being used
        if self.env == "mainnet":
            default_pk = settings.GRVT_MAINNET_PRIVATE_KEY
            default_api = settings.GRVT_MAINNET_API_KEY
            default_acc = settings.GRVT_MAINNET_TRADING_ACCOUNT_ID
        else:
            default_pk = settings.GRVT_PRIVATE_KEY
            default_api = settings.GRVT_API_KEY
            default_acc = settings.GRVT_TRADING_ACCOUNT_ID

        self.api_key = api_key or default_api
        self.private_key = private_key or default_pk
        self.account_id = account_id or default_acc
        
        if self.env == "testnet":
            self.edge_url = "https://edge.testnet.grvt.io"
            self.trades_url = "https://trades.testnet.grvt.io"
        else:
            self.edge_url = "https://edge.grvt.io"
            self.trades_url = "https://trades.grvt.io"
            
        if not all([self.api_key, self.private_key, self.account_id]):
            # We allow initialization without keys for testing, but login will fail
            pass

        self.session_token: Optional[str] = None
        self.eth_account = Account.from_key(self.private_key) if self.private_key else None

    async def login(self) -> str:
        """
        Authenticates with GRVT using API key and returns a session cookie.
        """
        url = f"{self.edge_url}/auth/api_key/login"
        payload = {
            "api_key": self.api_key,
            "account_id": self.account_id
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.post(url, json=payload)
            if response.status_code != 200:
                print(f"Login failed metadata: {response.status_code} - {response.text}")
            response.raise_for_status()
            
            # Extract cookies
            self.session_token = response.cookies.get("gravity")
            if not self.session_token:
                # Debug: print all available cookies
                print(f"DEBUG: Cookies found: {list(response.cookies.keys())}")
                # Try to find any cookie if 'gravity' is missing
                for name, value in response.cookies.items():
                    if "gravity" in name.lower():
                        self.session_token = value
                        break
            
            if not self.session_token:
                # Some versions might return it in the JSON still
                try:
                    data = response.json()
                    self.session_token = data.get("session_token")
                except:
                    pass
            
            if not self.session_token:
                raise ValueError(f"Login failed: No suitable cookie found. Headers: {response.headers}")
                
            return self.session_token

    def get_auth_headers(self) -> dict:
        if not self.session_token:
            raise ValueError("Not authenticated. Call login() first.")
        return {
            "Cookie": f"gravity={self.session_token}",
            "X-Grvt-Account-Id": self.account_id,
            "Content-Type": "application/json",
            "User-Agent": "DNAF-Bot/0.1"
        }

if __name__ == "__main__":
    import asyncio
    
    async def main():
        auth = GRVTAuth()
        if all([auth.api_key, auth.private_key, auth.account_id]):
            try:
                token = await auth.login()
                print(f"Login successful! Session Token: {token[:10]}...")
            except Exception as e:
                print(f"Login failed: {e}")
        else:
            print("Credentials missing in .env")

    asyncio.run(main())
