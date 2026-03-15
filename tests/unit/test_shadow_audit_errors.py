import pytest
from unittest.mock import AsyncMock

from dnaf.monitor.shadow import ShadowMonitor


@pytest.mark.asyncio
async def test_shadow_audit_returns_error_when_grvt_fetch_fails():
    grvt = AsyncMock()
    ext = AsyncMock()

    grvt.get_account_summary.side_effect = RuntimeError("grvt positions unavailable")
    ext.get_balances.return_value = {"total_equity": 100}
    ext.get_positions.return_value = {
        "positions": [
            {
                "market": "PUMP-USD",
                "size": 100,
                "side": "SHORT",
                "unrealised_pnl": 0,
                "realised_pnl": 0,
                "mark_price": 1,
                "open_price": 1,
            }
        ]
    }

    shadow = ShadowMonitor(grvt, ext)
    result = await shadow.audit_delta_neutrality()

    assert result["status"] == "ERROR"
    assert result["errors"]
    assert result["positions"] == {}
