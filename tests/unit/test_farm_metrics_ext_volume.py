from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from dnaf.reports.farm_metrics import build_ext_stats, fetch_ext_trades


def test_ext_weekly_volume_uses_trade_history_not_only_closed_positions():
    windows = [("Mar 17 - Mar 23", datetime(2026, 3, 17, tzinfo=timezone.utc), datetime(2026, 3, 23, 23, 59, 59, tzinfo=timezone.utc))]
    trades = [
        {
            "market": "XAG-USD",
            "qty": "35.0",
            "price": "71.6",
            "value": "2506.0",
            "fee": "0.5",
            "created_time": int(datetime(2026, 3, 19, 10, 0, tzinfo=timezone.utc).timestamp() * 1000),
        }
    ]
    positions = []

    results, rows = build_ext_stats(trades, positions, windows)

    assert results[0][1]["vol"] == 2506.0
    assert results[0][1]["pnl"] == 0.0
    assert rows[0]["Type"] == "TRADE"


def test_ext_weekly_pnl_still_comes_from_closed_positions():
    windows = [("Mar 17 - Mar 23", datetime(2026, 3, 17, tzinfo=timezone.utc), datetime(2026, 3, 23, 23, 59, 59, tzinfo=timezone.utc))]
    trades = []
    positions = [
        SimpleNamespace(
            market="XAG-USD",
            size="35.0",
            open_price="71.6",
            exit_price="72.1",
            closed_time=int(datetime(2026, 3, 19, 12, 0, tzinfo=timezone.utc).timestamp() * 1000),
            realised_pnl="15.0",
        )
    ]

    results, _ = build_ext_stats(trades, positions, windows)

    assert results[0][1]["pnl"] == 15.0


@pytest.mark.asyncio
async def test_fetch_ext_trades_returns_filtered_list():
    since_dt = datetime(2026, 3, 17, tzinfo=timezone.utc)
    old_trade = SimpleNamespace(created_time=int(datetime(2026, 3, 16, tzinfo=timezone.utc).timestamp() * 1000))
    new_trade = SimpleNamespace(
        created_time=int(datetime(2026, 3, 19, tzinfo=timezone.utc).timestamp() * 1000),
        market="XAG-USD",
        qty="35.0",
        price="71.6",
        value="2506.0",
        fee="0.5",
    )
    resp = SimpleNamespace(data=[new_trade, old_trade], cursor=None, next_cursor=None)
    client = SimpleNamespace(
        sdk_client=SimpleNamespace(
            account=SimpleNamespace(get_trades=AsyncMock(return_value=resp))
        )
    )

    trades = await fetch_ext_trades(client, since_dt)

    assert len(trades) == 1
    assert trades[0]["market"] == "XAG-USD"
