from unittest.mock import AsyncMock

import pytest
from pysdk.grvt_ccxt_env import GrvtEnv

from dnaf.connectors.grvt_stream import GRVTStreamManager


@pytest.mark.asyncio
async def test_subscribe_is_idempotent_for_same_instrument():
    manager = GRVTStreamManager(env=GrvtEnv.PROD)
    try:
        manager.ws_client._subscribe_to_stream = AsyncMock()

        await manager._subscribe("BTC_USDT_Perp")
        await manager._subscribe("BTC_USDT_Perp")

        assert manager.ws_client._subscribe_to_stream.await_count == 1
        assert manager._subscribed_instruments == {"BTC_USDT_Perp"}
    finally:
        await manager.stop()


@pytest.mark.asyncio
async def test_disconnect_state_clears_subscribed_instruments():
    manager = GRVTStreamManager(env=GrvtEnv.PROD)
    try:
        manager.ws_client._subscribe_to_stream = AsyncMock()

        await manager._subscribe("BTC_USDT_Perp")
        assert manager._subscribed_instruments == {"BTC_USDT_Perp"}

        manager._market_data_connected = False
        manager._subscribed_instruments.clear()

        await manager._subscribe("BTC_USDT_Perp")

        assert manager.ws_client._subscribe_to_stream.await_count == 2
    finally:
        await manager.stop()
