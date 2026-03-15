import asyncio
import json
import logging
from unittest.mock import Mock

import pytest
from pysdk.grvt_ccxt_env import GrvtEnv, GrvtWSEndpointType

from dnaf.connectors.grvt_stream import GrvtCcxtWSCustom


@pytest.mark.asyncio
async def test_ticker_messages_use_ticker_callback_without_warning(monkeypatch, caplog):
    ws = GrvtCcxtWSCustom(env=GrvtEnv.PROD)
    try:
        endpoint = GrvtWSEndpointType.MARKET_DATA
        ticker_callback = Mock()
        ws.ticker_callback = ticker_callback

        message = {
            "stream": "v1.ticker.s",
            "selector": "BTC_USDT_Perp@1000",
            "data": {
                "instrument": "BTC_USDT_Perp",
                "funding_rate": "0.01",
                "funding_interval_hours": 8,
            },
        }

        class _FakeSocket:
            async def recv(self):
                return json.dumps(message)

        ws.ws[endpoint] = _FakeSocket()
        ws.is_connection_open = lambda _: True

        async def _stop_wait_for(awaitable, timeout):
            result = await awaitable
            ws._shutdown = True
            return result

        monkeypatch.setattr(asyncio, "wait_for", _stop_wait_for)

        with caplog.at_level(logging.WARNING):
            await ws._read_messages(endpoint)

        ticker_callback.assert_called_once_with(message["data"])
        assert "No callback found for stream=v1.ticker.s" not in caplog.text
    finally:
        await ws.close()
