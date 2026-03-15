import asyncio
from pathlib import Path

from dnaf.storage.db import TradeLogger


def test_fill_alert_ids_persist_and_reload(tmp_path: Path):
    async def run_test():
        db = TradeLogger(str(tmp_path / "alerts.db"))
        await db.init_db()

        fill_id = "GRVT_123"
        assert await db.was_fill_alerted(fill_id) is False

        await db.record_fill_alert(fill_id, "GRVT", 1_700_000_000)

        assert await db.was_fill_alerted(fill_id) is True
        recent_ids = await db.get_recent_alerted_fill_ids(1_699_999_000)
        assert fill_id in recent_ids

    asyncio.run(run_test())
