import asyncio
from unittest.mock import AsyncMock

import pytest

from bot_service import DNAFService


def test_critical_task_failure_triggers_stop_and_records_fatal_error():
    async def run_test():
        service = object.__new__(DNAFService)
        service._critical_tasks = {}
        service._fatal_error = None
        service._stopping = False
        service.stop = AsyncMock()

        async def boom():
            raise RuntimeError("boom")

        task = service._spawn_critical_task("failing-task", boom())
        with pytest.raises(RuntimeError, match="boom"):
            await task

        await asyncio.sleep(0)

        service.stop.assert_awaited_once()
        assert isinstance(service._fatal_error, RuntimeError)
        assert str(service._fatal_error) == "Critical task 'failing-task' failed"
        assert isinstance(service._fatal_error.__cause__, RuntimeError)
        assert str(service._fatal_error.__cause__) == "boom"

    asyncio.run(run_test())


def test_start_raises_recorded_fatal_error_after_shutdown():
    async def run_test():
        service = object.__new__(DNAFService)
        service.env = "mainnet"
        service.running = True
        service._shutdown_complete = asyncio.Event()
        service._shutdown_lock = asyncio.Lock()
        service._critical_tasks = {}
        service._stopping = False
        fatal_error = RuntimeError("fatal")
        service._fatal_error = fatal_error
        service.executor = type("Executor", (), {"set_logger": lambda self, _: None})()
        service.risk = type(
            "Risk",
            (),
            {
                "set_logger": lambda self, _: None,
                "run_loops": AsyncMock(),
            },
        )()
        service.tg_bot = type(
            "Telegram",
            (),
            {
                "set_logger": lambda self, _: None,
                "start": AsyncMock(),
            },
        )()
        service.db = type("DB", (), {"init_db": AsyncMock()})()
        service.grvt = type(
            "GRVT",
            (),
            {
                "fetch_lite_funding_rates": AsyncMock(),
                "stream_manager": type("Stream", (), {"start": AsyncMock()})(),
            },
        )()
        service._run_startup_step = AsyncMock()

        def discard_task(_name, coro):
            coro.close()
            return None

        service._spawn_critical_task = discard_task

        async def trigger_shutdown():
            await asyncio.sleep(0)
            service._fatal_error = fatal_error
            service._shutdown_complete.set()

        asyncio.create_task(trigger_shutdown())

        with pytest.raises(RuntimeError, match="fatal"):
            await service.start()

    asyncio.run(run_test())
