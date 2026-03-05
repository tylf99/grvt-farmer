import os
import sys

# Setup paths
sys.path.append("/root/grvt-farmer")

from dnaf.config import settings

def debug_settings():
    print(f"CWD: {os.getcwd()}")
    print(f"DNAF_ENV: {os.getenv('DNAF_ENV')}")
    print(f"Settings ENV: {settings.ENV}")
    print(f"GRVT_API_KEY: {settings.GRVT_API_KEY is not None}")
    print(f"GRVT_MAINNET_API_KEY: {settings.GRVT_MAINNET_API_KEY is not None}")
    print(f"EXTENDED_STARK_KEY: {settings.EXTENDED_STARK_KEY is not None}")
    print(f"EXTENDED_MAINNET_STARK_KEY: {settings.EXTENDED_MAINNET_STARK_KEY is not None}")
    print(f"ext_active_stark: {settings.ext_active_stark is not None}")
    
    # Try to manually read .env
    env_path = os.path.join(os.getcwd(), ".env")
    if os.path.exists(env_path):
        print(f".env exists at {env_path}")
        with open(env_path, "r") as f:
            lines = [l.strip() for l in f.readlines() if "=" in l and not l.startswith("#")]
            print(f"Found {len(lines)} assignments in .env")
            for l in lines:
                if "STARK" in l:
                    print(f"  {l.split('=')[0]}=***")
    else:
        print(".env NOT FOUND in CWD")

if __name__ == "__main__":
    debug_settings()
