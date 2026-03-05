import asyncio
import json
import os
from datetime import datetime
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types

async def export_data():
    g = GRVTClient(GRVTAuth())
    e = ExtendedClient(ExtendedAuth())
    
    data = {
        "grvt_fills": [],
        "ext_positions": [],
        "ext_funding": [],
        "grvt_funding": [],
        "timestamp": datetime.now().isoformat()
    }
    
    since_ts = 1736812800000 # Jan 14
    
    print("Fetching EXT positions...")
    cursor = None
    while True:
        resp = await e.sdk_client.account.get_positions_history(limit=100, cursor=cursor)
        if not resp.data: break
        for p in resp.data:
            data["ext_positions"].append(json.loads(p.model_dump_json()))
        if len(resp.data) < 100 or not (hasattr(resp, "cursor") and resp.cursor): break
        cursor = resp.cursor

    print("Fetching GRVT fills...")
    cursor = None
    while True:
        req = types.ApiFillHistoryRequest(sub_account_id=g.auth.account_id, limit=1000, cursor=cursor)
        resp = await g.raw_client.fill_history_v1(req)
        if not resp.result: break
        for f in resp.result:
            # Manually convert dataclass to dict
            d = {k: str(v) if not isinstance(v, (int, float, bool, type(None))) else v for k,v in f.__dict__.items()}
            data["grvt_fills"].append(d)
        if not hasattr(resp, "cursor") or not resp.cursor: break
        cursor = resp.cursor

    print("Fetching EXT funding...")
    # x10 SDK might have funding endpoint
    try:
        f_resp = await e.sdk_client.account.get_funding_history(limit=100)
        if f_resp.data:
            for f in f_resp.data:
                data["ext_funding"].append(json.loads(f.model_dump_json()))
    except Exception as ex:
        print(f"EXT Funding failed: {ex}")

    print("Fetching GRVT funding...")
    try:
        gf_resp = await g.raw_client._post(True, g.raw_client.td_rpc + "/full/v1/funding_payment_history", 
                                       {"sub_account_id": g.auth.account_id, "limit": 1000})
        if "result" in gf_resp:
            data["grvt_funding"] = gf_resp["result"]
    except Exception as ex:
        print(f"GRVT Funding failed: {ex}")

    with open("golden_master_trades.json", "w") as f:
        json.dump(data, f, indent=2)
    print("Done! golden_master_trades.json created.")

if __name__ == "__main__":
    asyncio.run(export_data())
