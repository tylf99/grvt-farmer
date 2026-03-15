import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from dnaf.connectors.grvt_client import GRVTClient


@pytest.mark.asyncio
async def test_close_cancels_auth_task_and_clears_raw_session():
    client = object.__new__(GRVTClient)
    session = SimpleNamespace(closed=False)
    session.close = AsyncMock(side_effect=lambda: setattr(session, "closed", True))
    client.raw_client = SimpleNamespace(_session=session)
    client._stream_auth_task = asyncio.create_task(asyncio.sleep(60))

    await client.close()

    assert client._stream_auth_task is None
    assert session.closed is True
    assert client.raw_client._session is None


@pytest.mark.asyncio
async def test_close_runs_sdk_close_before_nulling_session():
    client = object.__new__(GRVTClient)
    session = SimpleNamespace(closed=False)
    session.close = AsyncMock(side_effect=lambda: setattr(session, "closed", True))
    raw_close = AsyncMock()
    client.raw_client = SimpleNamespace(close=raw_close, _session=session)
    client._stream_auth_task = None

    await client.close()

    raw_close.assert_awaited_once()
    assert session.closed is True
    assert client.raw_client._session is None
