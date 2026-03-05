from typing import Optional
from dnaf.config import settings

class ExtendedAuth:
    def __init__(self, api_key: Optional[str] = None, stark_key: Optional[str] = None, vault_id: Optional[str] = None, env: Optional[str] = None):
        self.api_key = api_key or settings.ext_active_api_key
        self.stark_key = stark_key or settings.ext_active_stark
        self.vault_id = vault_id or settings.ext_active_vault
        self.env = env or settings.ENV
        
        self.base_url = "https://api.starknet.sepolia.extended.exchange" if self.env == "testnet" else "https://api.starknet.extended.exchange"

    def get_auth_headers(self) -> dict:
        if not self.api_key:
            raise ValueError("Extended API Key is missing.")
        return {
            "x-api-key": self.api_key,
            "Content-Type": "application/json",
            "User-Agent": "DNAF-Bot/0.1"
        }

    # Starknet specific signing would go here for orders
    # For now, we focus on connectivity (API key)
