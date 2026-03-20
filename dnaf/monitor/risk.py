import asyncio
import logging
from typing import Dict, Any, Set
from dnaf.monitor.shadow import ShadowMonitor
from dnaf.monitor.reconciler import DBReconciler
from dnaf.alerts.telegram import TelegramAlerts
from dnaf.reports.pair_closure_report import PairClosureReporter
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dnaf.strategy.optimizer import MarketOptimizer
from dnaf.core.scheduler import WeeklyScheduler
from dnaf.reports.farm_metrics import collect_farm_metrics

import time
from typing import Dict, Any, Set, List

logger = logging.getLogger(__name__)

GRVT_POINT_FLOOR_USD = 25.0
EXT_POINT_FLOOR_USD = 2.0
BUFFER_CAUTION_THRESHOLD_PCT = 45.0
BUFFER_CRITICAL_THRESHOLD_PCT = 35.0

class RiskConsolidator:
    """
    V3 Central Intelligence: Orchestrates auditing, reconciliation, and margin safety.
    This is the 'Bulletproof' core that ensures capital safety and data integrity.
    """
    def __init__(self, grvt: GRVTClient, ext: ExtendedClient, db: TradeLogger, telegram: TelegramAlerts):
        self.grvt = grvt
        self.ext = ext
        self.db = db
        self.telegram = telegram
        
        self.optimizer = MarketOptimizer(grvt, ext)
        self.shadow = ShadowMonitor(grvt, ext)
        self.reconciler = DBReconciler(grvt, ext, db)
        self.scheduler = WeeklyScheduler(telegram)
        self.pair_reporter = PairClosureReporter(grvt, ext)
        
        self.active_alerts: Set[str] = set()
        self.seen_fill_ids: Set[str] = set()
        self.seen_pair_closures: Set[str] = set()  # Track reported pairs
        self.notified_24h: Set[str] = set()       # Track 24h age notifications
        self.startup_ts = time.time() - 600 # Look back 10 mins to catch trades during restart
        
        self.MARGIN_THRESHOLD = 0.80
        self.SETTLEMENT_DELAY = 30 # Seconds to wait for exchange APIs to sync
        self.AUTO_CORRECT_DESYNC_ENABLED = False
        self.last_execution_ts: Dict[str, float] = {} # asset -> timestamp
        self.log_callback = None
        self._running = False
        self._tasks: List[asyncio.Task] = []
        self.last_binding_platform: str | None = None
        self._farm_metrics_cache: Dict[str, Any] | None = None
        self._farm_metrics_cache_ts: float = 0.0
        self._grvt_fill_ws_subscribed = False
        self._ext_fill_ws_connected = False

    def set_logger(self, callback):
        self.log_callback = callback
        self.shadow.set_logger(callback)
        self.reconciler.log_callback = callback # Reconciler already has this? 

    def _log(self, msg: str):
        if self.log_callback:
            self.log_callback(msg)
        logger.info(msg)
        
    async def run_loops(self):
        """Starts all monitoring subprocesses."""
        self._running = True

        # 0. Immediate Startup Audit & Auto-Hedge Check
        self._log("🛡️ Performing Startup Risk Audit...")
        self.seen_fill_ids = set(await self.db.get_recent_alerted_fill_ids(self.startup_ts))
        await self.shadow.audit_delta_neutrality()
        await self._ensure_grvt_fill_stream()

        self._tasks = [
            asyncio.create_task(self.shadow.run_loop(interval=10)),
            asyncio.create_task(self.reconciler.run_loop(interval=3600)),
            asyncio.create_task(self.risk_sentinel_loop(interval=5)),
            asyncio.create_task(self.proactive_alert_loop(interval=300)),
            asyncio.create_task(self.scheduler_loop(interval=3600)),
            asyncio.create_task(self.ext_fill_stream_loop()),
            asyncio.create_task(self.fill_monitor_loop(interval=30)),
            asyncio.create_task(self.pair_closure_loop(interval=600)),  # Check every 10 mins
            asyncio.create_task(self.age_monitor_loop(interval=300)),   # Check every 5 mins
        ]
        self._log("✅ DNAF Risk Consolidator Integrated & Running.")
        try:
            await asyncio.gather(*self._tasks)
        finally:
            self._tasks = []

    async def _ensure_grvt_fill_stream(self):
        if self._grvt_fill_ws_subscribed:
            return
        try:
            from pysdk.grvt_ccxt_env import GrvtWSEndpointType

            await self.grvt.stream_manager.start_private()
            await self.grvt.stream_manager.ws_client.subscribe(
                "fill",
                self._on_grvt_fill_ws,
                ws_end_point_type=GrvtWSEndpointType.TRADE_DATA,
                params={},
            )
            self._grvt_fill_ws_subscribed = True
            self._log("✅ GRVT fill websocket alerts armed.")
        except Exception as e:
            logger.warning(f"GRVT fill websocket subscribe failed, falling back to polling only: {e}")

    async def _on_grvt_fill_ws(self, msg: Any):
        data = msg.get("data") or msg.get("feed") or msg
        await self._process_fill_alert("GRVT", data)

    async def stop(self):
        self._running = False
        self._grvt_fill_ws_subscribed = False
        self._ext_fill_ws_connected = False
        for task in self._tasks:
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []

    async def fill_monitor_loop(self, interval: int = 30):
        """
        Polls for new fills/trades on both exchanges and triggers alerts.
        Catches manual trades and bot trades alike.
        """
        while self._running:
            try:
                # 1. Check GRVT Fills
                # We need to access raw client fill history or wrapper
                # GRVTClient doesn't expose get_fill_history directly on self? 
                # It does via raw_client. Let's check wrapper or use raw.
                # raw_client.fill_history_v1
                try:
                    from pysdk import grvt_raw_types as types
                    req = types.ApiFillHistoryRequest(sub_account_id=self.grvt.auth.account_id, limit=5)
                    resp = await self.grvt.raw_client.fill_history_v1(req)
                    if resp.result:
                        for f in resp.result:
                            await self._process_fill_alert("GRVT", f)
                except Exception as e:
                    logger.warning(f"GRVT Fill Poll Error: {e}")

                # 2. Check EXT Trades
                if not self._ext_fill_ws_connected:
                    try:
                        trades = await self.ext.get_trades(limit=5)
                        for t in trades:
                            await self._process_fill_alert("EXT", t)
                    except Exception as e:
                        logger.warning(f"EXT Trade Poll Error: {e}")
                    
            except Exception as e:
                logger.error(f"Fill Monitor Loop Error: {e}")
                
            await asyncio.sleep(interval)

    async def _process_fill_alert(self, platform: str, fill: Any):
        """
        Normalizes fill data and sends alert if new.
        """
        try:
            # Normalize ID and TS
            if platform == "GRVT":
                if isinstance(fill, dict):
                    trade_id = str(fill.get("trade_id") or fill.get("id") or "")
                    ts = int(fill.get("event_time", 0)) / 1_000_000_000
                    pair = fill.get("instrument", "Unknown")
                    side = "BUY" if fill.get("is_buyer") else "SELL"
                    size = float(fill.get("size", 0) or 0)
                    price = float(fill.get("price", 0) or 0)
                else:
                    trade_id = str(fill.trade_id)
                    # event_time is ns
                    ts = int(fill.event_time) / 1_000_000_000
                    pair = fill.instrument
                    side = "BUY" if fill.is_buyer else "SELL"
                    size = float(fill.size or 0)
                    price = float(fill.price or 0)
            else: # EXT
                # dict or object
                if isinstance(fill, dict):
                    trade_id = str(fill.get('id', ''))
                    # created_time is ms
                    ts = int(fill.get('created_time', 0)) / 1000
                    pair = fill.get('market', 'Unknown')
                    side = str(fill.get('side', '')).upper()
                    # EXT uses 'qty' for trade size
                    size = float(fill.get('qty', 0) or fill.get('size', 0) or 0)
                    price = float(fill.get('price', 0) or 0)
                else:
                    trade_id = str(getattr(fill, 'id', ''))
                    ts = int(getattr(fill, 'created_time', 0)) / 1000
                    pair = getattr(fill, 'market', 'Unknown')
                    side = str(getattr(fill, 'side', '')).upper()
                    # object might use qty or size
                    size = float(getattr(fill, 'qty', 0) or getattr(fill, 'size', 0) or 0)
                    price = float(getattr(fill, 'price', 0) or 0)

            # Filter old or seen
            if ts < self.startup_ts:
                return
            
            # Combine platform+id to ensure uniqueness
            uid = f"{platform}_{trade_id}"
            if uid in self.seen_fill_ids:
                return

            if await self.db.was_fill_alerted(uid):
                self.seen_fill_ids.add(uid)
                return

            self.seen_fill_ids.add(uid)
            await self.db.record_fill_alert(uid, platform, ts)
            
            # Send Alert
            # Use unified alert format
            msg = (
                f"🚀 *New {platform} Trade Detected!*\n"
                f"Pair: `{pair}`\n"
                f"Side: `{side}`\n"
                f"Size: `{size}`\n"
                f"Price: `{price}`\n"
                f"Time: <t:{int(ts)}:R>"
            )
            # Fire and forget
            asyncio.create_task(self.telegram.send_message(msg))
            logger.info(f"📢 Alert sent for {uid}")

        except Exception as e:
            logger.error(f"Fill Alert Processing Error: {e}")

    async def ext_fill_stream_loop(self):
        """
        Keeps a private Extended account websocket alive and routes TRADE
        updates into the same dedupe/alert pipeline used by polling.
        """
        while self._running:
            try:
                self._ext_fill_ws_connected = False
                await self.ext.stream_account_updates(self._on_ext_account_ws)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logger.warning(f"EXT fill websocket error, falling back to polling: {e}")
            finally:
                self._ext_fill_ws_connected = False

            if self._running:
                await asyncio.sleep(2)

    async def _on_ext_account_ws(self, msg: Any):
        if not isinstance(msg, dict):
            return

        self._ext_fill_ws_connected = True
        data = msg.get("data") or {}
        trades = data.get("trades") or []
        for trade in trades:
            await self._process_fill_alert("EXT", trade)

    async def risk_sentinel_loop(self, interval: int = 5):
        """
        Consolidated Risk Sentinel: Checks Margin and Shadow Desync.
        """
        while self._running:
            try:
                # 1. Check Margin
                summary = await self.grvt.get_account_summary()
                equity = float(summary.get("total_equity") or 0)
                maint_margin = float(summary.get("maintenance_margin") or 0)
                
                if equity > 0:
                    margin_ratio = maint_margin / equity
                    if margin_ratio > self.MARGIN_THRESHOLD:
                        if "MARGIN_RISK" not in self.active_alerts:
                            self.active_alerts.add("MARGIN_RISK")
                            msg = f"⚠️ CRITICAL MARGIN RISK: {margin_ratio*100:.2f}% used!"
                            logger.error(msg)
                            await self.telegram.send_message(f"🚨 **{msg}**")
                    else:
                        self.active_alerts.discard("MARGIN_RISK")

                # 2. Check Shadow Desync
                audit = self.shadow.last_audit_data
                if audit.get("status") == "DESYNC":
                    if "DELTA_DESYNC" not in self.active_alerts:
                        self.active_alerts.add("DELTA_DESYNC")
                        imbalance = audit.get("delta_imbalance", 0)
                        msg = f"⚠️ DELTA DESYNC: {imbalance:.4f} net exposure!"
                        logger.warning(msg)
                        await self.telegram.send_message(f"🚨 **{msg}**\nAudit: {audit.get('positions')}")
                else:
                    self.active_alerts.discard("DELTA_DESYNC")

                # 3. Autonomous Correction
                if "DELTA_DESYNC" in self.active_alerts:
                    if self.AUTO_CORRECT_DESYNC_ENABLED:
                        await self.auto_correct_desync()
                    elif "AUTO_CORRECT_DISABLED" not in self.active_alerts:
                        self.active_alerts.add("AUTO_CORRECT_DISABLED")
                        await self.telegram.send_message(
                            "🛑 **AUTO-CORRECT DISABLED**\n"
                            "Possible desync detected. No automatic trades will be placed.\n"
                            "Use `/status` and review positions manually."
                        )
                else:
                    self.active_alerts.discard("AUTO_CORRECT_DISABLED")

            except Exception as e:
                logger.error(f"Risk Sentinel Step Failed: {e}")
                
            await asyncio.sleep(interval)

    def get_consolidated_metrics(self) -> Dict[str, Any]:
        """Provides a unified snapshot of the portolio state."""
        audit = self.shadow.last_audit_data
        upl = audit.get("total_upl", 0)
        realized = audit.get("total_realized", 0)
        return {
            "equity": audit.get("total_equity", 0),
            "net_delta": audit.get("delta_imbalance", 0),
            "upl": upl,
            "realized": realized,
            "total_pnl": float(upl) + float(realized),
            "status": audit.get("status", "OK"),
            "active_alerts": list(self.active_alerts)
        }

    async def _get_live_risk_snapshot(self) -> Dict[str, Any]:
        grvt_summary, ext_balance, ext_pos_resp = await asyncio.gather(
            self.grvt.get_account_summary(),
            self.ext.get_balances(),
            self.ext.get_positions(),
        )

        ext_positions = ext_pos_resp.get("positions", []) if isinstance(ext_pos_resp, dict) else []
        grvt_equity = float(grvt_summary.get("total_equity") or 0)
        ext_equity = float(ext_balance.get("total_equity") or 0)
        grvt_maint = float(grvt_summary.get("maintenance_margin") or 0)
        grvt_buffer_pct = ((grvt_equity - grvt_maint) / grvt_equity * 100) if grvt_equity > 0 else 0.0

        ext_margin_ratio = float(ext_balance.get("data", {}).get("margin_ratio", 0) or 0)
        ext_buffer_pct = max(0.0, (1.0 - ext_margin_ratio) * 100)

        weakest_ext_distance = None
        for pos in ext_positions:
            liq_price = float(pos.get("liquidation_price", 0) or 0)
            mark_price = float(pos.get("mark_price", 0) or 0)
            if liq_price <= 0 or mark_price <= 0:
                continue
            distance_pct = abs(mark_price - liq_price) / mark_price * 100
            if weakest_ext_distance is None or distance_pct < weakest_ext_distance:
                weakest_ext_distance = distance_pct

        weakest_platform = "GRVT" if grvt_buffer_pct <= ext_buffer_pct else "EXT"
        weakest_buffer_pct = min(grvt_buffer_pct, ext_buffer_pct)
        return {
            "grvt_equity": grvt_equity,
            "ext_equity": ext_equity,
            "grvt_buffer_pct": grvt_buffer_pct,
            "ext_buffer_pct": ext_buffer_pct,
            "weakest_platform": weakest_platform,
            "weakest_buffer_pct": weakest_buffer_pct,
            "weakest_ext_distance_pct": weakest_ext_distance,
        }

    async def proactive_alert_loop(self, interval: int = 300):
        while self._running:
            try:
                risk = await self._get_live_risk_snapshot()
                weakest_platform = risk["weakest_platform"]
                weakest_buffer_pct = risk["weakest_buffer_pct"]

                if self.last_binding_platform and weakest_platform != self.last_binding_platform:
                    await self.telegram.send_message(
                        f"🧭 **Binding Risk Side Changed**\n"
                        f"Now constrained by `{weakest_platform}`.\n"
                        f"Weakest buffer: `{weakest_buffer_pct:.1f}%`"
                    )
                self.last_binding_platform = weakest_platform

                if weakest_buffer_pct < BUFFER_CRITICAL_THRESHOLD_PCT:
                    if "WEAK_BUFFER_CRITICAL" not in self.active_alerts:
                        self.active_alerts.add("WEAK_BUFFER_CRITICAL")
                        self.active_alerts.discard("WEAK_BUFFER_CAUTION")
                        await self.telegram.send_message(
                            f"🚨 **DO NOT ADD**\n"
                            f"Weakest platform: `{weakest_platform}`\n"
                            f"Weakest buffer: `{weakest_buffer_pct:.1f}%`"
                        )
                elif weakest_buffer_pct < BUFFER_CAUTION_THRESHOLD_PCT:
                    self.active_alerts.discard("WEAK_BUFFER_CRITICAL")
                    if "WEAK_BUFFER_CAUTION" not in self.active_alerts:
                        self.active_alerts.add("WEAK_BUFFER_CAUTION")
                        await self.telegram.send_message(
                            f"⚠️ **Risk Tightening**\n"
                            f"Weakest platform: `{weakest_platform}`\n"
                            f"Weakest buffer: `{weakest_buffer_pct:.1f}%`\n"
                            f"Add size carefully."
                        )
                else:
                    recovered = (
                        "WEAK_BUFFER_CRITICAL" in self.active_alerts
                        or "WEAK_BUFFER_CAUTION" in self.active_alerts
                    )
                    self.active_alerts.discard("WEAK_BUFFER_CRITICAL")
                    self.active_alerts.discard("WEAK_BUFFER_CAUTION")
                    if recovered:
                        await self.telegram.send_message(
                            f"✅ **Risk Buffer Recovered**\n"
                            f"Weakest platform: `{weakest_platform}`\n"
                            f"Weakest buffer: `{weakest_buffer_pct:.1f}%`"
                        )

                report = await self._get_cached_farm_metrics(ttl_seconds=1800)
                latest = report["latest"]
                min_reward_value = (latest["grvt"]["points"] * GRVT_POINT_FLOOR_USD) + (latest["ext"]["points"] * EXT_POINT_FLOOR_USD)
                net_floor = latest["combined_pnl"] + min_reward_value

                if net_floor < 0:
                    if "REWARD_FLOOR_NEGATIVE" not in self.active_alerts:
                        self.active_alerts.add("REWARD_FLOOR_NEGATIVE")
                        await self.telegram.send_message(
                            f"📉 **Reward Floor Negative**\n"
                            f"Week: `{latest['week']}`\n"
                            f"Combined PnL: `${latest['combined_pnl']:+.2f}`\n"
                            f"Min reward floor: `${min_reward_value:.2f}`\n"
                            f"Net floor: `${net_floor:+.2f}`"
                        )
                else:
                    if "REWARD_FLOOR_NEGATIVE" in self.active_alerts:
                        self.active_alerts.discard("REWARD_FLOOR_NEGATIVE")
                        await self.telegram.send_message(
                            f"📈 **Reward Floor Recovered**\n"
                            f"Week: `{latest['week']}`\n"
                            f"Net floor: `${net_floor:+.2f}`"
                        )
            except Exception as e:
                logger.error(f"Proactive Alert Loop Error: {e}")

            await asyncio.sleep(interval)

    async def _get_cached_farm_metrics(self, ttl_seconds: int = 1800) -> Dict[str, Any]:
        now = time.time()
        if self._farm_metrics_cache and (now - self._farm_metrics_cache_ts) < ttl_seconds:
            return self._farm_metrics_cache

        report = await collect_farm_metrics(self.grvt, self.ext, include_partial=True)
        self._farm_metrics_cache = report
        self._farm_metrics_cache_ts = now
        return report

    async def scheduler_loop(self, interval: int = 3600):
        """Background loop for scheduled alerts (e.g., Tuesday Reset)."""
        while self._running:
            try:
                await self.scheduler.check_reminders()
            except Exception as e:
                logger.error(f"Scheduler Loop Error: {e}")
            await asyncio.sleep(interval)

    async def pair_closure_loop(self, interval: int = 600):
        """
        Monitors for closed trade pairs and sends detailed reports.
        Runs every 10 minutes to avoid spam.
        """
        while self._running:
            try:
                await asyncio.sleep(interval)
                
                # Detect closures in the last 15 minutes (with overlap for safety)
                closures = await self.pair_reporter.detect_recent_closures(lookback_minutes=15)
                
                for closure in closures:
                    # Generate unique ID for this pair
                    ext_id = str(getattr(closure['ext'], 'id', ''))
                    pair_id = f"{closure['asset']}_{ext_id}"
                    
                    # Skip if already reported
                    if pair_id in self.seen_pair_closures:
                        continue
                    
                    # Generate and send report
                    report = await self.pair_reporter.generate_pair_report(
                        closure['ext'],
                        closure['grvt'],
                        closure['asset']
                    )
                    
                    await self.telegram.send_message(report)
                    self.seen_pair_closures.add(pair_id)
                    self._log(f"📊 Pair closure report sent for {closure['asset']}")
                    
            except Exception as e:
                logger.error(f"Error in pair closure loop: {e}")
                await asyncio.sleep(interval)

    async def age_monitor_loop(self, interval: int = 300):
        """
        Monitors active positions and proactively notifies if they reach 24 hours.
        """
        self._log("🕒 Trade Age Monitor Loop Started.")
        while self._running:
            try:
                # 1. Get all active trades from DB
                open_trades = await self.db.get_all_open_trades()
                self._log(f"🕒 Age Check: found {len(open_trades)} potential trades in DB.")
                
                # Also get fresh positions from exchanges to verify they are still open
                active_positions = await self.shadow.get_all_positions()
                active_assets = {p['asset'] for p in active_positions}
                self._log(f"🕒 Active assets on exchanges: {list(active_assets)}")

                from datetime import datetime, timezone
                now = datetime.now(timezone.utc)

                for trade in open_trades:
                    asset = trade['pair']
                    if asset not in active_assets:
                        continue
                    
                    # Skip if already notified (Persistent Check)
                    if asset in self.notified_24h or trade.get('notified_24h'):
                        continue

                    # Parse SQLite timestamp (UTC)
                    try:
                        entry_time = datetime.strptime(trade['timestamp'], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                        age = now - entry_time
                        
                        if age.total_seconds() >= 86400: # 24 Hours
                            # Send proactive alert
                            days = age.days
                            hours = age.seconds // 3600
                            age_str = f"{days}d {hours}h" if days > 0 else f"{hours}h"
                            
                            msg = (
                                f"⏳ **Trade Maturity Alert: 24 Hours**\n"
                                f"Asset: `{asset}`\n"
                                f"Current Age: `{age_str}`\n\n"
                                f"Note: This trade is now incurring/earning significant funding. Check `/status` for PnL details."
                            )
                            await self.telegram.send_message(msg)
                            
                            # Persistence: Mark as notified in memory AND database
                            self.notified_24h.add(asset)
                            await self.db.mark_24h_notified(asset)
                            self._log(f"🔔 24h maturity alert sent and persisted for {asset}")
                            
                    except Exception as te:
                        logger.error(f"Error parsing timestamp for {asset}: {te}")
                        continue

            except Exception as e:
                logger.error(f"Error in age monitor loop: {e}")
            
            await asyncio.sleep(interval)

    def notify_execution(self, asset: str):
        """External call to silence auto-hedge during settlement window."""
        try:
            self.last_execution_ts[asset] = time.time()
            self._log(f"🛡️ Settlement Lock active for {asset} (10s)")
        except Exception as e:
            logger.error(f"Error in notify_execution: {e}")
    
    async def auto_correct_desync(self):
        """
        Autonomous market closes of unhedged legs.
        Restores delta-neutrality by hedging naked legs on EXT.
        """
        if not self.AUTO_CORRECT_DESYNC_ENABLED:
            self._log("🛑 Auto-correct desync is disabled. Skipping automatic hedge.")
            return

        audit = self.shadow.last_audit_data
        if audit.get("status") != "DESYNC":
            return

        positions = audit.get("positions", {})
        for sym, data in positions.items():
            net_delta = data.get("net_delta", 0)
            asset = sym.split("-")[0]
            
            # 1. Threshold Check
            if abs(net_delta) < 0.0001:
                continue
            
            # 2. Settlement Delay: Don't hedge if we just traded this asset
            now = time.time()
            last_exec = self.last_execution_ts.get(asset, 0)
            if now - last_exec < self.SETTLEMENT_DELAY:
                self._log(f"⏳ Post-trade settlement in progress for {asset}. Skipping auto-hedge.")
                continue
            
            ext_market = f"{asset}-USD"
            
            # 3. Delta Quantum Check: Don't hedge if delta is below exchange minimum lot size
            min_size = await self.ext.get_instrument_min_size(ext_market)
            if abs(net_delta) < min_size:
                self._log(f"💤 SUB-MINIMUM DELTA: {asset} ({abs(net_delta):.4f} < {min_size}). Ignoring.")
                continue
            
            # If net_delta is positive (GRVT Long > EXT Short or EXT Short missing)
            # -> Need to SELL on EXT
            # If net_delta is negative (GRVT Short > EXT Long or EXT Long missing)
            # -> Need to BUY on EXT
            
            side = "SELL" if net_delta > 0 else "BUY"
            size = abs(float(net_delta))
            
            self._log(f"💊 AUTO-CORRECTING DESYNC: {asset} | Side: {side} | Size: {size}")
            
            try:
                # Update tracker immediately to prevent race conditions
                self.last_execution_ts[asset] = time.time()
                
                res = await self.ext.execute_market_order_smart(ext_market, side, size)
                if res.get("success"):
                    msg = f"✅ AUTO-HEDGED: {asset} neutralized ({side} {size} on EXT)."
                    self._log(msg)
                    await self.telegram.send_message(msg)
                    # Wait for settlement before re-auditing
                    await asyncio.sleep(5)
                    await self.shadow.audit_delta_neutrality()
                else:
                    self._log(f"❌ AUTO-HEDGE FAILED: {asset} | {res}")
            except Exception as e:
                self._log(f"❌ AUTO-HEDGE CRASHED: {asset} | {e}")
