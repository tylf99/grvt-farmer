import asyncio
import sys
import types
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

if "fast_stark_crypto" not in sys.modules:
    fast_stark_crypto = types.ModuleType("fast_stark_crypto")
    fast_stark_crypto.get_public_key = lambda stark_key: 123
    sys.modules["fast_stark_crypto"] = fast_stark_crypto

if "x10" not in sys.modules:
    x10 = types.ModuleType("x10")
    perpetual = types.ModuleType("x10.perpetual")
    trading_client = types.ModuleType("x10.perpetual.trading_client")
    trading_client_impl = types.ModuleType("x10.perpetual.trading_client.trading_client")
    accounts = types.ModuleType("x10.perpetual.accounts")
    configuration = types.ModuleType("x10.perpetual.configuration")
    orders = types.ModuleType("x10.perpetual.orders")

    trading_client_impl.PerpetualTradingClient = object
    accounts.StarkPerpetualAccount = object
    configuration.TESTNET_CONFIG = object()
    configuration.MAINNET_CONFIG = object()
    orders.OrderSide = types.SimpleNamespace(
        BUY=types.SimpleNamespace(name="BUY"),
        SELL=types.SimpleNamespace(name="SELL"),
    )
    orders.TimeInForce = types.SimpleNamespace(GTT="GTT", IOC="IOC")

    sys.modules["x10"] = x10
    sys.modules["x10.perpetual"] = perpetual
    sys.modules["x10.perpetual.trading_client"] = trading_client
    sys.modules["x10.perpetual.trading_client.trading_client"] = trading_client_impl
    sys.modules["x10.perpetual.accounts"] = accounts
    sys.modules["x10.perpetual.configuration"] = configuration
    sys.modules["x10.perpetual.orders"] = orders

from dnaf.connectors.extended_client import ExtendedClient


@pytest.fixture
def mock_auth():
    auth = MagicMock()
    auth.stark_key = "0x123"
    auth.base_url = "https://api.test.com"
    auth.api_key = "key"
    auth.api_secret = "secret"
    auth.passphrase = "pass"
    auth.vault_id = 123
    auth.env = "mainnet"
    return auth


@pytest.mark.asyncio
async def test_get_execution_market_reuses_recent_refresh_for_concurrent_calls(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                client._ensure_markets = AsyncMock()
                client.markets_dict = {}
                client.markets_cache_time = 0

                market = MagicMock()
                market.name = "XAU-USD"
                market.market_stats.mark_price = Decimal("4464.46")

                release = asyncio.Event()
                call_count = 0

                async def fake_get_markets():
                    nonlocal call_count
                    call_count += 1
                    await release.wait()
                    return MagicMock(data=[market])

                client.sdk_client = MagicMock()
                client.sdk_client.markets_info.get_markets = AsyncMock(side_effect=fake_get_markets)

                task_a = asyncio.create_task(client._get_execution_market("XAU-USD", freshness_ttl=0.5))
                task_b = asyncio.create_task(client._get_execution_market("XAU-USD", freshness_ttl=0.5))
                await asyncio.sleep(0)
                release.set()

                market_a, market_b = await asyncio.gather(task_a, task_b)

                assert market_a is market
                assert market_b is market
                assert call_count == 1


@pytest.mark.asyncio
async def test_ensure_markets_dedupes_cold_start_refresh(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)

                market = MagicMock()
                market.name = "BTC-USD"

                release = asyncio.Event()
                call_count = 0

                async def fake_get_markets():
                    nonlocal call_count
                    call_count += 1
                    await release.wait()
                    return MagicMock(data=[market])

                client.sdk_client = MagicMock()
                client.sdk_client.account.get_balance = AsyncMock(return_value=MagicMock(data=None))
                client.sdk_client.markets_info.get_markets = AsyncMock(side_effect=fake_get_markets)

                task_a = asyncio.create_task(client._ensure_markets())
                task_b = asyncio.create_task(client._ensure_markets())
                await asyncio.sleep(0)
                release.set()
                await asyncio.gather(task_a, task_b)

                assert call_count == 1
                assert client.markets_dict["BTC-USD"] is market


@pytest.mark.asyncio
async def test_get_execution_market_returns_stale_cache_while_refresh_runs(mock_auth):
    with patch("dnaf.connectors.extended_client.PerpetualTradingClient", autospec=True):
        with patch("dnaf.connectors.extended_client.StarkPerpetualAccount", autospec=True):
            with patch("dnaf.connectors.extended_client.get_public_key", return_value=123):
                client = ExtendedClient(mock_auth)
                client._ensure_markets = AsyncMock()

                stale_market = MagicMock()
                stale_market.name = "XAU-USD"
                stale_market.market_stats.mark_price = Decimal("4400")
                client.markets_dict = {"XAU-USD": stale_market}
                client.markets_cache_time = 0

                release = asyncio.Event()

                async def fake_get_markets():
                    await release.wait()
                    refreshed_market = MagicMock()
                    refreshed_market.name = "BTC-USD"
                    return MagicMock(data=[refreshed_market])

                client.sdk_client = MagicMock()
                client.sdk_client.markets_info.get_markets = AsyncMock(side_effect=fake_get_markets)

                returned_market = await client._get_execution_market("XAU-USD", freshness_ttl=0.5)
                assert returned_market is stale_market

                assert client._market_refresh_task is not None
                release.set()
                await client._market_refresh_task

                assert client.markets_dict["XAU-USD"] is stale_market
                assert client.markets_dict["BTC-USD"].name == "BTC-USD"
                assert "XAU-USD" not in client.market_refresh_times
                assert "BTC-USD" in client.market_refresh_times
