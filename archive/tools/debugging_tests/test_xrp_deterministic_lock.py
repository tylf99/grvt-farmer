import asyncio
import unittest
import sys
import os
import aiosqlite

# Mock the database before importing anything that uses it
sys.path.append(os.getcwd())

class TestDeterministicLock(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        from dnaf.storage.db import TradeLogger
        # Use a real file for the test to avoid :memory: connection isolation issues
        self.test_db = "/tmp/test_deterministic.db"
        if os.path.exists(self.test_db):
            os.remove(self.test_db)
        self.db = TradeLogger(self.test_db)
        await self.db.init_db()

    async def asyncTearDown(self):
        if os.path.exists(self.test_db):
            os.remove(self.test_db)

    async def test_ghost_hash_collision_prevention(self):
        """
        Simulate the exact race condition:
        1. Bot places order, logs with client_id="xyz" and grvt_id="0x00" (placeholder).
        2. Watchdog receives fill event with client_id="xyz" and grvt_id="REAL_HASH".
        3. Watchdog checks if lock exists. It MUST block.
        """
        client_id = "deterministic-client-unique-id"
        
        # 1. Bot Logs PRECLAIM_LOCK with client_id
        await self.db.log_trade(
            pair="XRP", grvt_id="0x00", ext_id="PRE_CLAIM_LOCK",
            side="SELL", size=0.0, p_grvt=1.40, p_ext=0.0, delta=0.0,
            status="PRECLAIM_LOCK", client_id=client_id
        )
        
        # 2. Watchdog checks for existing trade using REAL HASH + CLIENT ID
        # Previous fail: it only checked REAL HASH, which wasn't in DB yet.
        real_hash = "0xABC123_REAL_HASH"
        
        # Expert check: systematic-debugging logic
        exists = await self.db.check_grvt_id_exists(real_hash, client_id=client_id)
        
        self.assertTrue(exists, "Lock MUST be found via client_id even if grvt_id is still 0x00")
        print("\n✅ Verification Step 1: Client-ID lock discovery successful (Ghost Hash bypassed).")

    async def test_watchdog_bypass_prevention(self):
        """Verify that the lock fails correctly for legitimately different trades."""
        await self.db.log_trade(
            pair="XRP", grvt_id="0x00", ext_id="PRE_CLAIM_LOCK",
            side="SELL", size=0.0, p_grvt=1.40, p_ext=0.0, delta=0.0,
            status="PRECLAIM_LOCK", client_id="id-1"
        )
        
        # New trade with different IDs should NOT be blocked
        exists = await self.db.check_grvt_id_exists("different-hash", client_id="id-2")
        self.assertFalse(exists, "Legitimate manual trades should not be blocked")
        print("✅ Verification Step 2: Lock correctly distinguishes between unique trades.")

if __name__ == "__main__":
    unittest.main()
