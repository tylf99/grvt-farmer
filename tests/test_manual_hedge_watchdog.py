import asyncio
from unittest.mock import AsyncMock

import pytest

from manual_hedge_watchdog import ManualHedgeWatchdog


@pytest.mark.asyncio
async def test_watchdog_starts_with_lazy_clients():
    watchdog = ManualHedgeWatchdog(env="testnet")

    assert watchdog.grvt is None
    assert watchdog.ext is None


@pytest.mark.asyncio
async def test_watchdog_ignores_bot_originated_fill():
    watchdog = ManualHedgeWatchdog(env="testnet")
    watchdog.storage = AsyncMock()
    watchdog.storage.get_trade_by_grvt_ref = AsyncMock(
        return_value={"status": "PRECLAIM_LOCK", "diagnostics": None}
    )
    watchdog.storage.claim_manual_fill_processing = AsyncMock(return_value=True)
    watchdog._process_manual_fill = AsyncMock()

    await watchdog._on_fill_message(
        {
            "data": {
                "order_id": "bot-order",
                "trade_id": "fill-1",
                "instrument": "ETH_USDT_Perp",
                "side": "BUY",
                "size": "1.25",
                "price": "2200",
            }
        }
    )

    watchdog.storage.get_trade_by_grvt_ref.assert_awaited_once_with("bot-order", client_id=None)
    watchdog.storage.claim_manual_fill_processing.assert_not_awaited()
    watchdog._process_manual_fill.assert_not_awaited()


@pytest.mark.asyncio
async def test_watchdog_dedupes_fill_and_normalizes_manual_ui_schema():
    watchdog = ManualHedgeWatchdog(env="testnet")
    watchdog.storage = AsyncMock()
    watchdog.storage.get_trade_by_grvt_ref = AsyncMock(return_value=None)
    watchdog.storage.claim_manual_fill_processing = AsyncMock(side_effect=[True, False])
    release = asyncio.Event()
    seen = []

    async def fake_process(payload):
        seen.append(payload)
        await release.wait()

    watchdog._process_manual_fill = AsyncMock(side_effect=fake_process)

    msg = {
        "data": {
            "order_id": "manual-order",
            "trade_id": "fill-42",
            "instrument": "HYPE_USDT_Perp",
            "is_buyer": True,
            "size": "4.33",
            "price": "13.72",
        }
    }

    await watchdog._on_fill_message(msg)
    await asyncio.sleep(0)
    await watchdog._on_fill_message(msg)
    release.set()
    await asyncio.sleep(0)

    watchdog._process_manual_fill.assert_awaited_once()
    payload = seen[0]
    assert payload["fill_id"] == "fill-42"
    assert payload["asset"] == "HYPE"
    assert payload["side"] == "BUY"
    assert payload["size"] == 4.33
    assert payload["price"] == 13.72


@pytest.mark.asyncio
async def test_watchdog_processes_manual_fill_and_logs_success():
    watchdog = ManualHedgeWatchdog(env="testnet")
    watchdog.storage = AsyncMock()
    watchdog.storage.log_trade = AsyncMock(return_value=77)
    watchdog.storage.log_attribution_event = AsyncMock()
    watchdog.storage.update_trade_runtime = AsyncMock()
    watchdog.storage.finalize_manual_fill_processing = AsyncMock()
    watchdog.ext = AsyncMock()
    watchdog.ext.get_instrument_precision = AsyncMock(return_value=0.1)
    watchdog.ext.get_instrument_min_size = AsyncMock(return_value=0.1)
    watchdog.ext.execute_market_order_smart = AsyncMock(
        return_value={
            "success": True,
            "order_id": "ext-123",
            "filled_size": 2.0,
            "avg_price": 101.25,
            "diagnostics": {"attempts": []},
        }
    )

    await watchdog._process_manual_fill(
        {
            "fill_id": "fill-9",
            "trade_id": "fill-9",
            "order_id": "grvt-123",
            "client_id": None,
            "asset": "BTC",
            "side": "BUY",
            "size": 2.0,
            "price": 100.0,
            "raw": {},
        }
    )

    watchdog.ext.execute_market_order_smart.assert_awaited_once_with("BTC-USD", "SELL", 2.0)
    watchdog.storage.update_trade_runtime.assert_awaited_once()
    _, kwargs = watchdog.storage.update_trade_runtime.await_args
    assert kwargs["status"] == "MANUAL_HEDGE_COMPLETE"
    assert kwargs["ext_order_id"] == "ext-123"
    assert watchdog.storage.finalize_manual_fill_processing.await_count == 2
    assert watchdog.storage.log_attribution_event.await_count == 2


@pytest.mark.asyncio
async def test_watchdog_does_not_treat_prior_manual_row_as_bot_trade():
    watchdog = ManualHedgeWatchdog(env="testnet")
    watchdog.storage = AsyncMock()
    watchdog.storage.get_trade_by_grvt_ref = AsyncMock(
        return_value={
            "status": "MANUAL_HEDGE_PENDING",
            "diagnostics": '{"source":"manual_watchdog","fill_id":"earlier-fill"}',
        }
    )
    watchdog.storage.claim_manual_fill_processing = AsyncMock(return_value=True)
    watchdog._process_manual_fill = AsyncMock()

    await watchdog._on_fill_message(
        {
            "data": {
                "order_id": "manual-order",
                "trade_id": "fill-43",
                "instrument": "HYPE_USDT_Perp",
                "side": "BUY",
                "size": "1.25",
                "price": "13.72",
            }
        }
    )
    await asyncio.sleep(0)

    watchdog._process_manual_fill.assert_awaited_once()


@pytest.mark.asyncio
async def test_watchdog_allows_multiple_claimed_fills_to_run_without_serializing_callback():
    watchdog = ManualHedgeWatchdog(env="testnet")
    watchdog.storage = AsyncMock()
    watchdog.storage.get_trade_by_grvt_ref = AsyncMock(return_value=None)
    watchdog.storage.claim_manual_fill_processing = AsyncMock(side_effect=[True, True])
    release = asyncio.Event()
    started = []

    async def fake_process(payload):
        started.append(payload["fill_id"])
        await release.wait()

    watchdog._process_manual_fill = AsyncMock(side_effect=fake_process)

    msg_a = {
        "data": {
            "order_id": "manual-a",
            "trade_id": "fill-a",
            "instrument": "HYPE_USDT_Perp",
            "side": "BUY",
            "size": "1.00",
            "price": "13.72",
        }
    }
    msg_b = {
        "data": {
            "order_id": "manual-b",
            "trade_id": "fill-b",
            "instrument": "HYPE_USDT_Perp",
            "side": "BUY",
            "size": "2.00",
            "price": "13.73",
        }
    }

    await watchdog._on_fill_message(msg_a)
    await watchdog._on_fill_message(msg_b)
    await asyncio.sleep(0)

    assert started == ["fill-a", "fill-b"]

    release.set()
    await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_watchdog_marks_partial_when_quantized_hedge_leaves_residual():
    watchdog = ManualHedgeWatchdog(env="testnet")
    watchdog.storage = AsyncMock()
    watchdog.storage.log_trade = AsyncMock(return_value=88)
    watchdog.storage.log_attribution_event = AsyncMock()
    watchdog.storage.update_trade_runtime = AsyncMock()
    watchdog.storage.finalize_manual_fill_processing = AsyncMock()
    watchdog.ext = AsyncMock()
    watchdog.ext.get_instrument_precision = AsyncMock(return_value=0.1)
    watchdog.ext.get_instrument_min_size = AsyncMock(return_value=0.1)
    watchdog.ext.execute_market_order_smart = AsyncMock(
        return_value={
            "success": True,
            "order_id": "ext-456",
            "filled_size": 2.0,
            "avg_price": 201.0,
            "diagnostics": {"attempts": []},
        }
    )

    await watchdog._process_manual_fill(
        {
            "fill_id": "fill-10",
            "trade_id": "fill-10",
            "order_id": "grvt-456",
            "client_id": None,
            "asset": "ETH",
            "side": "BUY",
            "size": 2.07,
            "price": 200.0,
            "raw": {},
        }
    )

    watchdog.ext.execute_market_order_smart.assert_awaited_once_with("ETH-USD", "SELL", 2.0)
    _, kwargs = watchdog.storage.update_trade_runtime.await_args
    assert kwargs["status"] == "MANUAL_HEDGE_PARTIAL"
    assert kwargs["net_delta"] == pytest.approx(0.07)


@pytest.mark.asyncio
async def test_watchdog_quantizes_non_decimal_step_sizes_correctly():
    watchdog = ManualHedgeWatchdog(env="testnet")
    watchdog.ext = AsyncMock()
    watchdog.ext.get_instrument_precision = AsyncMock(return_value=0.25)
    watchdog.ext.get_instrument_min_size = AsyncMock(return_value=0.25)

    sizing = await watchdog._quantize_ext_hedge_size("SOL-USD", 1.37)

    assert sizing["hedge_size"] == pytest.approx(1.25)
