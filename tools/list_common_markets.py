import asyncio
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient

async def list_markets():
    print("Listing Markets on Testnet...")
    grvt = GRVTClient(GRVTAuth())
    ext = ExtendedClient(ExtendedAuth())
    
    await grvt._ensure_instruments()
    grvt_mkts = sorted([i.split("_")[0] for i in grvt.instruments.keys()])
    
    await ext._ensure_markets()
    ext_mkts = sorted([m.split("-")[0] for m in ext.markets_dict.keys()])
    
    common = sorted(list(set(grvt_mkts) & set(ext_mkts)))
    print(f"\nGRVT Assets: {grvt_mkts}")
    print(f"\nEXT Assets: {ext_mkts}")
    print(f"\nCOMMON Assets: {common}")
    
    await grvt.close()
    await ext.close()

if __name__ == "__main__":
    asyncio.run(list_markets())
