import aiosqlite
import json
from typing import Optional, List, Dict, Any
from dnaf.config import settings

class TradeLogger:
    def __init__(self, db_path: str = settings.DB_PATH):
        self.db_path = db_path

    async def init_db(self):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    pair TEXT,
                    grvt_order_id TEXT,
                    ext_order_id TEXT,
                    side TEXT,
                    size REAL,
                    price_grvt REAL,
                    price_ext REAL,
                    net_delta REAL,
                    status TEXT,
                    closed_at DATETIME,
                    hold_duration INTEGER,
                    grvt_client_id TEXT,
                    notified_24h BOOLEAN DEFAULT 0,
                    error_message TEXT,
                    diagnostics TEXT
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS alerted_fills (
                    fill_id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    trade_timestamp REAL NOT NULL,
                    alerted_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # Migration: Ensure new columns exist
            try:
                await db.execute("ALTER TABLE trades ADD COLUMN grvt_client_id TEXT")
            except Exception:
                pass
            try:
                await db.execute("ALTER TABLE trades ADD COLUMN notified_24h BOOLEAN DEFAULT 0")
            except Exception:
                pass
            try:
                await db.execute("ALTER TABLE trades ADD COLUMN error_message TEXT")
            except Exception:
                pass
            try:
                await db.execute("ALTER TABLE trades ADD COLUMN diagnostics TEXT")
            except Exception:
                pass
            await db.execute("""
                DELETE FROM alerted_fills
                WHERE trade_timestamp < strftime('%s', 'now') - 86400
            """)
            await db.commit()

    async def log_trade(
        self,
        pair: str,
        grvt_id: str,
        ext_id: str,
        side: str,
        size: float,
        p_grvt: float,
        p_ext: float,
        delta: float,
        status: str,
        client_id: Optional[str] = None,
        error_message: Optional[str] = None,
        diagnostics: Optional[Dict[str, Any]] = None,
    ):
        diagnostics_json = json.dumps(diagnostics) if diagnostics is not None else None
        async with aiosqlite.connect(self.db_path) as db:
            # Check if this is an upgrade of a PRECLAIM_LOCK (check both IDs)
            query = "SELECT id FROM trades WHERE (grvt_order_id = ? OR (grvt_client_id = ? AND grvt_client_id IS NOT NULL)) AND status = 'PRECLAIM_LOCK'"
            async with db.execute(query, (grvt_id, client_id)) as cursor:
                row = await cursor.fetchone()
            
            if row:
                trade_id = row[0]
                await db.execute("""
                    UPDATE trades 
                    SET pair=?, grvt_order_id=?, ext_order_id=?, side=?, size=?, price_grvt=?, price_ext=?, net_delta=?, status=?, grvt_client_id=?, error_message=?, diagnostics=?
                    WHERE id=?
                """, (pair, grvt_id, ext_id, side, size, p_grvt, p_ext, delta, status, client_id, error_message, diagnostics_json, trade_id))
                await db.commit()
                return trade_id
            
            # Standard INSERT for new trades or initial locks
            await db.execute("""
                INSERT INTO trades (pair, grvt_order_id, ext_order_id, side, size, price_grvt, price_ext, net_delta, status, grvt_client_id, error_message, diagnostics)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (pair, grvt_id, ext_id, side, size, p_grvt, p_ext, delta, status, client_id, error_message, diagnostics_json))
            await db.commit()
            # Return the last inserted row ID for later updates
            cursor = await db.execute("SELECT last_insert_rowid()")
            last_row = await cursor.fetchone()
            return last_row[0] if last_row else None

    async def update_trade_status(
        self,
        trade_id: int,
        status: str,
        ext_order_id: Optional[str] = None,
        error_message: Optional[str] = None,
        diagnostics: Optional[Dict[str, Any]] = None,
    ):
        diagnostics_json = json.dumps(diagnostics) if diagnostics is not None else None
        async with aiosqlite.connect(self.db_path) as db:
            fields = ["status = ?"]
            params: List[Any] = [status]
            if ext_order_id is not None:
                fields.append("ext_order_id = ?")
                params.append(ext_order_id)
            if error_message is not None:
                fields.append("error_message = ?")
                params.append(error_message)
            if diagnostics is not None:
                fields.append("diagnostics = ?")
                params.append(diagnostics_json)
            params.append(trade_id)
            await db.execute(
                f"UPDATE trades SET {', '.join(fields)} WHERE id = ?",
                params,
            )
            await db.commit()

    async def update_trade_size(self, trade_id: int, size: float):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE trades SET size = ? WHERE id = ?", (size, trade_id))
            await db.commit()

    async def finalize_unwind(self, trade_id: int, net_delta: float, p_grvt: float, p_ext: float):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE trades SET net_delta = ?, price_grvt = ?, price_ext = ? WHERE id = ?
            """, (net_delta, p_grvt, p_ext, trade_id))
            await db.commit()

    async def get_trades(self, limit: int = 100) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM trades WHERE status != 'PRECLAIM_LOCK' ORDER BY timestamp DESC LIMIT ?", (limit,)) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]

    async def get_trade_by_pair(self, pair: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            # Account for various success/open statuses from logging
            query = """
                SELECT * FROM trades 
                WHERE pair = ? 
                AND status IN ('OPEN', 'SUCCESS', 'COMPLETE', 'FILLED', 'UNWIND_PENDING', 'UNWIND_FAILED') 
                ORDER BY timestamp DESC LIMIT 1
            """
            async with db.execute(query, (pair,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def check_grvt_id_exists(self, grvt_id: str, client_id: Optional[str] = None) -> bool:
        """Lock verification checking both the exchange hash and the local client ID."""
        async with aiosqlite.connect(self.db_path) as db:
            query = "SELECT 1 FROM trades WHERE grvt_order_id = ? OR (grvt_client_id = ? AND grvt_client_id IS NOT NULL) LIMIT 1"
            async with db.execute(query, (grvt_id, client_id)) as cursor:
                row = await cursor.fetchone()
                return bool(row)
    async def get_all_open_trades(self) -> List[Dict[str, Any]]:
        """Fetches the most recent active/open trade per pair."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT t.*
                FROM trades t
                INNER JOIN (
                    SELECT pair, MAX(timestamp) AS max_timestamp
                    FROM trades
                    WHERE status IN ('OPEN', 'SUCCESS', 'COMPLETE', 'FILLED', 'UNWIND_PENDING', 'UNWIND_FAILED')
                    GROUP BY pair
                ) latest
                    ON t.pair = latest.pair
                   AND t.timestamp = latest.max_timestamp
                WHERE t.status IN ('OPEN', 'SUCCESS', 'COMPLETE', 'FILLED', 'UNWIND_PENDING', 'UNWIND_FAILED')
                ORDER BY t.timestamp DESC
            """
            async with db.execute(query) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]

    async def mark_24h_notified(self, pair: str):
        """Marks the most recent open trade for a pair as 24h notified."""
        async with aiosqlite.connect(self.db_path) as db:
            query = """
                UPDATE trades 
                SET notified_24h = 1 
                WHERE pair = ? 
                AND status IN ('OPEN', 'SUCCESS', 'COMPLETE', 'FILLED', 'UNWIND_PENDING', 'UNWIND_FAILED')
                AND id = (SELECT id FROM trades WHERE pair = ? ORDER BY timestamp DESC LIMIT 1)
            """
            await db.execute(query, (pair, pair))
            await db.commit()

    async def get_recent_alerted_fill_ids(self, since_ts: float) -> List[str]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT fill_id FROM alerted_fills WHERE trade_timestamp >= ?",
                (since_ts,),
            ) as cursor:
                rows = await cursor.fetchall()
                return [row[0] for row in rows]

    async def was_fill_alerted(self, fill_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM alerted_fills WHERE fill_id = ? LIMIT 1",
                (fill_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return bool(row)

    async def record_fill_alert(self, fill_id: str, platform: str, trade_timestamp: float):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT OR IGNORE INTO alerted_fills (fill_id, platform, trade_timestamp)
                VALUES (?, ?, ?)
                """,
                (fill_id, platform, trade_timestamp),
            )
            await db.commit()
