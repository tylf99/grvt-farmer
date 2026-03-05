import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional

class Settings(BaseSettings):
    # Global Toggle: 'testnet' or 'mainnet'
    ENV: str = "testnet"

    # Testnet Credentials
    GRVT_PRIVATE_KEY: Optional[str] = None
    GRVT_API_KEY: Optional[str] = None
    GRVT_TRADING_ACCOUNT_ID: Optional[str] = None
    
    EXTENDED_STARK_KEY: Optional[str] = None
    EXTENDED_API_KEY: Optional[str] = None
    EXTENDED_VAULT_ID: Optional[str] = None

    # Mainnet Credentials
    GRVT_MAINNET_PRIVATE_KEY: Optional[str] = None
    GRVT_MAINNET_API_KEY: Optional[str] = None
    GRVT_MAINNET_TRADING_ACCOUNT_ID: Optional[str] = None
    
    EXTENDED_MAINNET_STARK_KEY: Optional[str] = None
    EXTENDED_MAINNET_API_KEY: Optional[str] = None
    EXTENDED_MAINNET_VAULT_ID: Optional[str] = None
    
    # Smart Getters
    @property
    def grvt_active_pk(self) -> str:
        return self.GRVT_MAINNET_PRIVATE_KEY if self.ENV == "mainnet" else self.GRVT_PRIVATE_KEY
    
    @property
    def grvt_active_api_key(self) -> str:
        return self.GRVT_MAINNET_API_KEY if self.ENV == "mainnet" else self.GRVT_API_KEY

    @property
    def grvt_active_subaccount(self) -> str:
        return self.GRVT_MAINNET_TRADING_ACCOUNT_ID if self.ENV == "mainnet" else self.GRVT_TRADING_ACCOUNT_ID

    @property
    def ext_active_stark(self) -> str:
        return self.EXTENDED_MAINNET_STARK_KEY if self.ENV == "mainnet" else self.EXTENDED_STARK_KEY

    @property
    def ext_active_api_key(self) -> str:
        return self.EXTENDED_MAINNET_API_KEY if self.ENV == "mainnet" else self.EXTENDED_API_KEY

    @property
    def ext_active_vault(self) -> str:
        return self.EXTENDED_MAINNET_VAULT_ID if self.ENV == "mainnet" else self.EXTENDED_VAULT_ID

    # Alerts
    TELEGRAM_BOT_TOKEN: Optional[str] = None
    TELEGRAM_CHAT_ID: Optional[str] = None
    
    # App Config
    LOG_LEVEL: str = "INFO"
    DB_PATH: str = "dnaf_trades.db"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
