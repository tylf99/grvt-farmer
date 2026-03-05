import asyncio
from unittest.mock import AsyncMock, MagicMock
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.grvt import GRVTAuth

# Mock structures to match pysdk
class MockOrderState:
    def __init__(self, status, traded_size, avg_pricing):
        self.status = MagicMock()
        self.status.value = status
        self.traded_size = traded_size # List of strings
        self.avg_fill_price = avg_pricing # List of strings

class MockOrder:
    def __init__(self, order_id, state):
        self.order_id = order_id
        self.state = state
        self.__dict__ = {"order_id": order_id, "state": state}

class MockResponse:
    def __init__(self, result):
        self.result = result

async def verify_flattening():
    print("🧪 Testing GRVT get_order Flattening Logic...")
    
    # 1. Setup Mock SDK Response
    # Order is partially filled, no order_id yet (0x00 placeholder)
    mock_metadata = MagicMock()
    mock_metadata.client_order_id = "cl_999"
    
    mock_state = MockOrderState("OPEN", ["0.55"], ["50000.0"])
    mock_order = MockOrder("0x00", mock_state)
    mock_order.metadata = mock_metadata
    mock_order.__dict__.update({"order_id": "0x00", "metadata": mock_metadata})
    
    mock_api_resp = MockResponse(mock_order)
    
    # 2. Initialize Client with Mocks
    mock_auth = MagicMock(spec=GRVTAuth)
    mock_auth.account_id = "acc_test"
    mock_auth.trades_url = "https://trades.testnet.grvt.io"
    mock_auth.edge_url = "https://edge.testnet.grvt.io"
    mock_auth.api_key = "test_key"
    mock_auth.private_key = "0x" + "a" * 64
    mock_auth.env = "testnet"
    
    client = GRVTClient(mock_auth)
    client.raw_client = MagicMock()
    # Mock base calls
    client.raw_client.get_all_instruments_v1 = AsyncMock(return_value=MockResponse([]))
    # Mock placement to return the same mock response
    client.raw_client.create_order_v1 = AsyncMock(return_value=mock_api_resp)
    # Mock polling to return the same mock response
    client.raw_client.get_order_v1 = AsyncMock(return_value=mock_api_resp)
    
    # Test Placement Return
    place_res = await client.place_limit_order("ETH_USDT_Perp", "BUY", "0.1", "2000")
    print(f"   Placement Result IDs: order_id={place_res.get('order_id')}, client_oid={place_res.get('client_order_id')}")
    assert place_res['client_order_id'] is not None
    
    # 3. Call get_order using the IDs
    flat_order = await client.get_order(order_id=place_res.get('order_id'), client_order_id=place_res.get('client_order_id'))
    
    # 4. Verify Flattening
    print(f"   Returned Status: {flat_order.get('status')}")
    print(f"   Returned Fill Size: {flat_order.get('filled_size')}")
    
    # ASSERTS
    assert flat_order['status'] == "OPEN"
    assert flat_order['filled_size'] == 0.55
    
    print("✅ Flattening Test Passed!")

    # 5. Test Terminal State (FILLED)
    print("\n🧪 Testing Terminal State (FILLED)...")
    mock_state_filled = MockOrderState("FILLED", ["1.0"], ["50100.0"])
    mock_order_filled = MockOrder("ord_456", mock_state_filled)
    client.raw_client.get_order_v1 = AsyncMock(return_value=MockResponse(mock_order_filled))
    
    flat_filled = await client.get_order(order_id="ord_456")
    print(f"   Returned Status: {flat_filled.get('status')}")
    print(f"   Returned Fill Size: {flat_filled.get('filled_size')}")
    
    assert flat_filled['status'] == "FILLED"
    assert flat_filled['filled_size'] == 1.0
    
    print("✅ Terminal State Test Passed!")

if __name__ == "__main__":
    asyncio.run(verify_flattening())
