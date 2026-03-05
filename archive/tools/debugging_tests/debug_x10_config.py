from x10.perpetual.configuration import TESTNET_CONFIG
print("--- TESTNET_CONFIG Inspection ---")
for attr in dir(TESTNET_CONFIG):
    if not attr.startswith("_"):
        try:
            val = getattr(TESTNET_CONFIG, attr)
            print(f"{attr}: {val}")
        except:
            pass
