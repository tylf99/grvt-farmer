import aiosqlite
import json
import os
import sqlite3
from typing import Optional, List, Dict, Any
from dnaf.config import settings

class TradeLogger:
    ACTIVE_TRADE_STATUSES = (
        'OPEN', 'SUCCESS', 'ACTIVE', 'VERIFYING', 'COMPLETE', 'FILLED',
        'UNWIND_PENDING', 'UNWIND_FAILED',
        'CIRCUIT_BREAKER', 'CLOSE_INCOMPLETE', 'VERIFY_FAILED',
        'MANUAL_HEDGE_PENDING', 'MANUAL_HEDGE_PARTIAL', 'MANUAL_HEDGE_FAILED'
    )

    def __init__(self, db_path: str = settings.DB_PATH):
        self.db_path = db_path

    @property
    def _active_status_placeholders(self) -> str:
        return ", ".join("?" for _ in self.ACTIVE_TRADE_STATUSES)

    @property
    def _pending_fill_fallback_path(self) -> str:
        return f"{self.db_path}.pending_fill_alerts.json"

    def _read_pending_fill_fallback(self) -> Dict[str, Dict[str, Any]]:
        if not os.path.exists(self._pending_fill_fallback_path):
            return {}
        try:
            with open(self._pending_fill_fallback_path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _write_pending_fill_fallback(self, payload: Dict[str, Dict[str, Any]]):
        tmp_path = f"{self._pending_fill_fallback_path}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        os.replace(tmp_path, self._pending_fill_fallback_path)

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
            await db.execute("""
                CREATE TABLE IF NOT EXISTS pending_fill_alerts (
                    fill_id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    trade_timestamp REAL NOT NULL,
                    first_failed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    last_failed_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS manual_watchdog_processed_fills (
                    fill_id TEXT PRIMARY KEY,
                    grvt_order_id TEXT NOT NULL,
                    grvt_client_id TEXT,
                    state TEXT NOT NULL DEFAULT 'CLAIMED',
                    trade_id INTEGER,
                    ext_order_id TEXT,
                    notes TEXT,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    processed_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS unwind_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    asset TEXT NOT NULL,
                    trade_id INTEGER,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    grvt_order_id TEXT,
                    ext_order_id TEXT,
                    initial_grvt_size REAL DEFAULT 0,
                    initial_ext_size REAL DEFAULT 0,
                    grvt_closed_size REAL DEFAULT 0,
                    ext_closed_size REAL DEFAULT 0,
                    residual_grvt REAL DEFAULT 0,
                    residual_ext REAL DEFAULT 0,
                    last_seen_grvt_filled REAL DEFAULT 0,
                    error_message TEXT,
                    diagnostics TEXT,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS trade_attribution_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trade_id INTEGER,
                    pair TEXT NOT NULL,
                    asset TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    venue TEXT,
                    captured_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                    metrics TEXT NOT NULL,
                    FOREIGN KEY(trade_id) REFERENCES trades(id)
                )
            """)
            await db.execute("""
                CREATE INDEX IF NOT EXISTS idx_trade_attr_trade_id
                ON trade_attribution_events(trade_id, captured_at)
            """)
            await db.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS idx_unwind_runs_active_asset
                ON unwind_runs(asset)
                WHERE status IN ('PENDING', 'ACTIVE', 'VERIFYING')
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
            try:
                await db.execute("ALTER TABLE manual_watchdog_processed_fills ADD COLUMN state TEXT NOT NULL DEFAULT 'CLAIMED'")
            except Exception:
                pass
            try:
                await db.execute("ALTER TABLE manual_watchdog_processed_fills ADD COLUMN trade_id INTEGER")
            except Exception:
                pass
            try:
                await db.execute("ALTER TABLE manual_watchdog_processed_fills ADD COLUMN ext_order_id TEXT")
            except Exception:
                pass
            try:
                await db.execute("ALTER TABLE manual_watchdog_processed_fills ADD COLUMN notes TEXT")
            except Exception:
                pass
            try:
                await db.execute("ALTER TABLE manual_watchdog_processed_fills ADD COLUMN updated_at DATETIME DEFAULT CURRENT_TIMESTAMP")
            except Exception:
                pass
            await db.execute("""
                DELETE FROM alerted_fills
                WHERE trade_timestamp < strftime('%s', 'now') - 86400
            """)
            await db.execute("""
                DELETE FROM pending_fill_alerts
                WHERE trade_timestamp < strftime('%s', 'now') - 86400 * 30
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

    async def update_trade_runtime(
        self,
        trade_id: int,
        *,
        status: Optional[str] = None,
        grvt_order_id: Optional[str] = None,
        ext_order_id: Optional[str] = None,
        size: Optional[float] = None,
        price_grvt: Optional[float] = None,
        price_ext: Optional[float] = None,
        net_delta: Optional[float] = None,
        error_message: Optional[str] = None,
        diagnostics: Optional[Dict[str, Any]] = None,
    ):
        diagnostics_json = json.dumps(diagnostics) if diagnostics is not None else None
        async with aiosqlite.connect(self.db_path) as db:
            fields: List[str] = []
            params: List[Any] = []
            if status is not None:
                fields.append("status = ?")
                params.append(status)
            if grvt_order_id is not None:
                fields.append("grvt_order_id = ?")
                params.append(grvt_order_id)
            if ext_order_id is not None:
                fields.append("ext_order_id = ?")
                params.append(ext_order_id)
            if size is not None:
                fields.append("size = ?")
                params.append(size)
            if price_grvt is not None:
                fields.append("price_grvt = ?")
                params.append(price_grvt)
            if price_ext is not None:
                fields.append("price_ext = ?")
                params.append(price_ext)
            if net_delta is not None:
                fields.append("net_delta = ?")
                params.append(net_delta)
            if error_message is not None:
                fields.append("error_message = ?")
                params.append(error_message)
            if diagnostics is not None:
                fields.append("diagnostics = ?")
                params.append(diagnostics_json)
            if not fields:
                return
            params.append(trade_id)
            await db.execute(f"UPDATE trades SET {', '.join(fields)} WHERE id = ?", params)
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

    async def log_attribution_event(
        self,
        *,
        trade_id: Optional[int],
        pair: str,
        asset: str,
        event_type: str,
        metrics: Dict[str, Any],
        venue: Optional[str] = None,
    ) -> Optional[int]:
        metrics_json = json.dumps(metrics)
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO trade_attribution_events (
                    trade_id, pair, asset, event_type, venue, metrics
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (trade_id, pair, asset, event_type, venue, metrics_json),
            )
            await db.commit()
            return cursor.lastrowid

    async def get_attribution_events(
        self,
        *,
        trade_id: Optional[int] = None,
        pair: Optional[str] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT * FROM trade_attribution_events
                WHERE (? IS NULL OR trade_id = ?)
                  AND (? IS NULL OR pair = ?)
                ORDER BY captured_at DESC, id DESC
                LIMIT ?
            """
            async with db.execute(query, (trade_id, trade_id, pair, pair, limit)) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]

    async def get_trade_by_pair(self, pair: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT * FROM trades 
                WHERE pair = ? 
                AND side != 'UNWIND'
                AND status IN ({placeholders})
                ORDER BY timestamp DESC LIMIT 1
            """.format(placeholders=self._active_status_placeholders)
            async with db.execute(query, (pair, *self.ACTIVE_TRADE_STATUSES)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def get_trade_by_id(self, trade_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM trades WHERE id = ?", (trade_id,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def get_active_unwind(self, pair: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT * FROM trades
                WHERE pair = ?
                  AND side = 'UNWIND'
                  AND status = 'UNWIND_PENDING'
                ORDER BY id DESC
                LIMIT 1
            """
            async with db.execute(query, (pair,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def create_unwind_run(
        self,
        *,
        asset: str,
        trade_id: Optional[int],
        mode: str,
        initial_grvt_size: float,
        initial_ext_size: float,
    ) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            created = False
            try:
                cursor = await db.execute(
                    """
                    INSERT INTO unwind_runs (
                        asset, trade_id, mode, status,
                        initial_grvt_size, initial_ext_size,
                        residual_grvt, residual_ext
                    )
                    VALUES (?, ?, ?, 'PENDING', ?, ?, ?, ?)
                    """,
                    (
                        asset,
                        trade_id,
                        mode,
                        initial_grvt_size,
                        initial_ext_size,
                        initial_grvt_size,
                        initial_ext_size,
                    ),
                )
                await db.commit()
                run_id = cursor.lastrowid
                created = True
            except sqlite3.IntegrityError:
                query = """
                    SELECT * FROM unwind_runs
                    WHERE asset = ?
                      AND status IN ('PENDING', 'ACTIVE', 'VERIFYING')
                    ORDER BY id DESC
                    LIMIT 1
                """
                async with db.execute(query, (asset,)) as cursor:
                    row = await cursor.fetchone()
                    return {**dict(row), "_created": False} if row else None

            async with db.execute("SELECT * FROM unwind_runs WHERE id = ?", (run_id,)) as cursor:
                row = await cursor.fetchone()
                return {**dict(row), "_created": created} if row else None

    async def update_unwind_run(
        self,
        run_id: int,
        *,
        trade_id: Optional[int] = None,
        status: Optional[str] = None,
        grvt_order_id: Optional[str] = None,
        ext_order_id: Optional[str] = None,
        grvt_closed_size: Optional[float] = None,
        ext_closed_size: Optional[float] = None,
        residual_grvt: Optional[float] = None,
        residual_ext: Optional[float] = None,
        last_seen_grvt_filled: Optional[float] = None,
        error_message: Optional[str] = None,
        diagnostics: Optional[Dict[str, Any]] = None,
    ):
        diagnostics_json = json.dumps(diagnostics) if diagnostics is not None else None
        async with aiosqlite.connect(self.db_path) as db:
            fields: List[str] = ["updated_at = CURRENT_TIMESTAMP"]
            params: List[Any] = []
            if trade_id is not None:
                fields.append("trade_id = ?")
                params.append(trade_id)
            if status is not None:
                fields.append("status = ?")
                params.append(status)
            if grvt_order_id is not None:
                fields.append("grvt_order_id = ?")
                params.append(grvt_order_id)
            if ext_order_id is not None:
                fields.append("ext_order_id = ?")
                params.append(ext_order_id)
            if grvt_closed_size is not None:
                fields.append("grvt_closed_size = ?")
                params.append(grvt_closed_size)
            if ext_closed_size is not None:
                fields.append("ext_closed_size = ?")
                params.append(ext_closed_size)
            if residual_grvt is not None:
                fields.append("residual_grvt = ?")
                params.append(residual_grvt)
            if residual_ext is not None:
                fields.append("residual_ext = ?")
                params.append(residual_ext)
            if last_seen_grvt_filled is not None:
                fields.append("last_seen_grvt_filled = ?")
                params.append(last_seen_grvt_filled)
            if error_message is not None:
                fields.append("error_message = ?")
                params.append(error_message)
            if diagnostics is not None:
                fields.append("diagnostics = ?")
                params.append(diagnostics_json)
            params.append(run_id)
            await db.execute(f"UPDATE unwind_runs SET {', '.join(fields)} WHERE id = ?", params)
            await db.commit()

    async def get_unwind_run(self, run_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT * FROM unwind_runs WHERE id = ?", (run_id,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def get_active_unwind_run(self, asset: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT * FROM unwind_runs
                WHERE asset = ?
                  AND status IN ('PENDING', 'ACTIVE', 'VERIFYING')
                ORDER BY id DESC
                LIMIT 1
            """
            async with db.execute(query, (asset,)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def list_recoverable_unwind_runs(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT * FROM unwind_runs
                WHERE status IN ('PENDING', 'ACTIVE', 'VERIFYING')
                ORDER BY id ASC
            """
            async with db.execute(query) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]

    async def check_grvt_id_exists(self, grvt_id: str, client_id: Optional[str] = None) -> bool:
        """Lock verification checking both the exchange hash and the local client ID."""
        async with aiosqlite.connect(self.db_path) as db:
            query = "SELECT 1 FROM trades WHERE grvt_order_id = ? OR (grvt_client_id = ? AND grvt_client_id IS NOT NULL) LIMIT 1"
            async with db.execute(query, (grvt_id, client_id)) as cursor:
                row = await cursor.fetchone()
                return bool(row)

    async def get_trade_by_grvt_ref(
        self,
        grvt_id: str,
        *,
        client_id: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT *
                FROM trades
                WHERE grvt_order_id = ?
                   OR (grvt_client_id = ? AND grvt_client_id IS NOT NULL)
                ORDER BY id DESC
                LIMIT 1
            """
            async with db.execute(query, (grvt_id, client_id)) as cursor:
                row = await cursor.fetchone()
                return dict(row) if row else None

    async def was_manual_fill_processed(self, fill_id: str) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT 1 FROM manual_watchdog_processed_fills WHERE fill_id = ? LIMIT 1",
                (fill_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return bool(row)

    async def claim_manual_fill_processing(
        self,
        *,
        fill_id: str,
        grvt_order_id: str,
        client_id: Optional[str] = None,
        stale_after_seconds: int = 90,
    ) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT OR IGNORE INTO manual_watchdog_processed_fills (
                    fill_id, grvt_order_id, grvt_client_id, state, updated_at
                ) VALUES (?, ?, ?, 'CLAIMED', CURRENT_TIMESTAMP)
                """,
                (fill_id, grvt_order_id, client_id),
            )
            if cursor.rowcount > 0:
                await db.commit()
                return True

            stale_window = f"-{max(1, int(stale_after_seconds))} seconds"
            cursor = await db.execute(
                """
                UPDATE manual_watchdog_processed_fills
                SET grvt_order_id = ?,
                    grvt_client_id = ?,
                    state = 'CLAIMED',
                    notes = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE fill_id = ?
                  AND state = 'CLAIMED'
                  AND trade_id IS NULL
                  AND ext_order_id IS NULL
                  AND updated_at <= datetime('now', ?)
                """,
                (grvt_order_id, client_id, fill_id, stale_window),
            )
            await db.commit()
            return cursor.rowcount > 0

    async def finalize_manual_fill_processing(
        self,
        *,
        fill_id: str,
        state: str,
        trade_id: Optional[int] = None,
        ext_order_id: Optional[str] = None,
        notes: Optional[str] = None,
    ):
        async with aiosqlite.connect(self.db_path) as db:
            fields = ["state = ?", "updated_at = CURRENT_TIMESTAMP"]
            params: List[Any] = [state]
            if trade_id is not None:
                fields.append("trade_id = ?")
                params.append(trade_id)
            if ext_order_id is not None:
                fields.append("ext_order_id = ?")
                params.append(ext_order_id)
            if notes is not None:
                fields.append("notes = ?")
                params.append(notes)
            params.append(fill_id)
            await db.execute(
                f"UPDATE manual_watchdog_processed_fills SET {', '.join(fields)} WHERE fill_id = ?",
                params,
            )
            await db.commit()

    async def record_manual_fill_processed(
        self,
        *,
        fill_id: str,
        grvt_order_id: str,
        client_id: Optional[str] = None,
    ):
        claimed = await self.claim_manual_fill_processing(
            fill_id=fill_id,
            grvt_order_id=grvt_order_id,
            client_id=client_id,
        )
        if claimed:
            await self.finalize_manual_fill_processing(fill_id=fill_id, state="PROCESSED")
    async def get_all_open_trades(self) -> List[Dict[str, Any]]:
        """Fetches the most recent non-unwind active/open trade per pair."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            query = """
                SELECT t.*
                FROM trades t
                INNER JOIN (
                    SELECT pair, MAX(timestamp) AS max_timestamp
                    FROM trades
                    WHERE side != 'UNWIND'
                      AND status IN ({placeholders})
                    GROUP BY pair
                ) latest
                    ON t.pair = latest.pair
                   AND t.timestamp = latest.max_timestamp
                WHERE t.side != 'UNWIND'
                  AND t.status IN ({placeholders})
                ORDER BY t.timestamp DESC
            """.format(placeholders=self._active_status_placeholders)
            params = (*self.ACTIVE_TRADE_STATUSES, *self.ACTIVE_TRADE_STATUSES)
            async with db.execute(query, params) as cursor:
                rows = await cursor.fetchall()
                return [dict(row) for row in rows]

    async def mark_24h_notified(self, pair: str):
        """Marks the most recent non-unwind active trade for a pair as 24h notified."""
        async with aiosqlite.connect(self.db_path) as db:
            query = """
                UPDATE trades 
                SET notified_24h = 1 
                WHERE pair = ? 
                AND side != 'UNWIND'
                AND status IN ({placeholders})
                AND id = (
                    SELECT id FROM trades
                    WHERE pair = ?
                      AND side != 'UNWIND'
                      AND status IN ({placeholders})
                    ORDER BY timestamp DESC LIMIT 1
                )
            """.format(placeholders=self._active_status_placeholders)
            params = (pair, *self.ACTIVE_TRADE_STATUSES, pair, *self.ACTIVE_TRADE_STATUSES)
            await db.execute(query, params)
            await db.commit()

    async def get_recent_alerted_fill_ids(self, since_ts: float) -> List[str]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT fill_id FROM alerted_fills WHERE trade_timestamp >= ?",
                (since_ts,),
            ) as cursor:
                rows = await cursor.fetchall()
                return [row[0] for row in rows]

    async def get_latest_alerted_fill_timestamp(self) -> Optional[float]:
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT MAX(trade_timestamp) FROM alerted_fills",
            ) as cursor:
                row = await cursor.fetchone()
                if not row or row[0] is None:
                    return None
                return float(row[0])

    async def get_oldest_pending_fill_timestamp(self) -> Optional[float]:
        db_min: Optional[float] = None
        try:
            async with aiosqlite.connect(self.db_path) as db:
                async with db.execute(
                    "SELECT MIN(trade_timestamp) FROM pending_fill_alerts",
                ) as cursor:
                    row = await cursor.fetchone()
                    if row and row[0] is not None:
                        db_min = float(row[0])
        except Exception:
            db_min = None

        fallback = self._read_pending_fill_fallback()
        fallback_ts = [
            float(item["trade_timestamp"])
            for item in fallback.values()
            if isinstance(item, dict) and item.get("trade_timestamp") is not None
        ]
        fallback_min = min(fallback_ts) if fallback_ts else None

        candidates = [ts for ts in [db_min, fallback_min] if ts is not None]
        return min(candidates) if candidates else None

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

    async def record_pending_fill_alert(self, fill_id: str, platform: str, trade_timestamp: float):
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    """
                    INSERT INTO pending_fill_alerts (fill_id, platform, trade_timestamp)
                    VALUES (?, ?, ?)
                    ON CONFLICT(fill_id) DO UPDATE SET
                        platform = excluded.platform,
                        trade_timestamp = excluded.trade_timestamp,
                        last_failed_at = CURRENT_TIMESTAMP
                    """,
                    (fill_id, platform, trade_timestamp),
                )
                await db.commit()
        except Exception:
            fallback = self._read_pending_fill_fallback()
            fallback[fill_id] = {
                "platform": platform,
                "trade_timestamp": trade_timestamp,
            }
            self._write_pending_fill_fallback(fallback)

    async def clear_pending_fill_alert(self, fill_id: str):
        try:
            async with aiosqlite.connect(self.db_path) as db:
                await db.execute(
                    "DELETE FROM pending_fill_alerts WHERE fill_id = ?",
                    (fill_id,),
                )
                await db.commit()
        except Exception:
            pass

        fallback = self._read_pending_fill_fallback()
        if fill_id in fallback:
            fallback.pop(fill_id, None)
            self._write_pending_fill_fallback(fallback)
