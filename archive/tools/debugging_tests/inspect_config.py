from x10.perpetual.configuration import MAINNET_CONFIG, TESTNET_CONFIG

print("--- MAINNET_CONFIG ---")
for field in dir(MAINNET_CONFIG):
    if not field.startswith("_"):
        print(f"{field}: {getattr(MAINNET_CONFIG, field)}")

print("\n--- TESTNET_CONFIG ---")
for field in dir(TESTNET_CONFIG):
    if not field.startswith("_"):
        print(f"{field}: {getattr(TESTNET_CONFIG, field)}")
