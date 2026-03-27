import asyncio
import logging
import httpx
import time
import re
from decimal import Decimal
from pathlib import Path
from typing import Optional, Dict, List, Any
from dnaf.config import settings
from dnaf.ops.watchdog_health import collect_watchdog_health, format_watchdog_health
from dnaf.reports.farm_metrics import collect_farm_metrics
from dnaf.reports.pnl_report import PnLReportGenerator

logger = logging.getLogger(__name__)

GRVT_POINT_FLOOR_USD = 25.0
EXT_POINT_FLOOR_USD = 2.0
DEFAULT_OPERATING_LEVERAGE = 10.0
LIQ_SAFE_THRESHOLD_PCT = 20.0
LIQ_CAUTION_THRESHOLD_PCT = 12.0
TRADE_LEVERAGE_OPTIONS = (10, 15, 20, 25)

class TelegramBot:
    def __init__(self, executor, risk_consolidator):
        self.executor = executor
        self.risk = risk_consolidator
        self.log_sink = None # Terminal log callback
        self.token = settings.TELEGRAM_BOT_TOKEN
        self.chat_id = settings.TELEGRAM_CHAT_ID
        self.base_url = f"https://api.telegram.org/bot{self.token}"
        self.last_update_id = 0
        self.is_running = False
        self.trade_pending = {} # chat_id -> temp_trade_info

    def set_logger(self, log_func):
        self.log_sink = log_func

    def _log(self, msg: str):
        if self.log_sink:
            self.log_sink(f"🤖 [TG] {msg}")
        logger.info(msg)

    async def start(self):
        if not self.token or not self.chat_id:
            logger.warning("Telegram Bot Token/ChatID missing. Remote operator disabled.")
            return
        
        self.is_running = True
        self._log("Telegram Operator Bot Starting...")
        await self.setup_commands()
        self._log("✅ Telegram Operator Bot Fully Active.")
        await self.poll_loop()

    async def setup_commands(self):
        """Registers commands with Telegram for the Menu button."""
        url = f"{self.base_url}/setMyCommands"
        commands = [
            {"command": "status", "description": "Unified Portfolio View (Equity, Delta, PnL)"},
            {"command": "farm", "description": "Unified farm console (reward floor + risk)"},
            {"command": "risk", "description": "Liquidation and margin buffer view"},
            {"command": "week", "description": "Current week volume, pnl, points, floor EV"},
            {"command": "addcap", "description": "Max add size, or preview asset/notional risk"},
            {"command": "rates", "description": "Top 5 Directional APY Opps"},
            {"command": "pnl", "description": "Total PnL from closed farming trades"},
            {"command": "trade", "description": "Execute [asset] [usd] - Atomic Maker/Taker"},
            {"command": "close", "description": "Smart Unwind for [asset] with tiered execution"},
            {"command": "close_force", "description": "Emergency close [asset] with max slippage (3%)"},
            {"command": "oi", "description": "Top 10 Open Interest Assets (GRVT + EXT)"}
        ]
        try:
            async with httpx.AsyncClient() as client:
                resp = await client.post(url, json={"commands": commands})
                if resp.status_code == 200:
                    logger.info("✅ Telegram Menu Commands Registered.")
                else:
                    logger.warning(f"Failed to set bot commands: {resp.text}")
        except Exception as e:
            logger.error(f"Error setting bot commands: {e}")

    async def poll_loop(self):
        """Main polling loop with built-in auto-recovery for stalled connections."""
        self._log("🚀 Telegram Polling Loop Started.")
        consecutive_errors = 0
        
        while self.is_running:
            try:
                async with httpx.AsyncClient(timeout=30) as client:
                    while self.is_running:
                        try:
                            import json
                            params = {
                                "offset": self.last_update_id + 1,
                                "timeout": 20,
                                "allowed_updates": "[]"
                            }
                            resp = await client.get(f"{self.base_url}/getUpdates", params=params)
                            
                            if resp.status_code == 200:
                                data = resp.json()
                                results = data.get("result", [])
                                
                                # Update Heartbeat File for Watchdog
                                try:
                                    with open("/tmp/dnaf_heartbeat", "w") as f:
                                        f.write(str(int(time.time())))
                                except Exception as e:
                                    logger.error(f"Failed to write heartbeat: {e}")

                                # Log progress occasionally so we know it's alive
                                if time.time() % 300 < 1: # roughly every 5 min
                                    self._log(f"📡 Heartbeat: Polling active (Offset: {self.last_update_id + 1})")
                                
                                for update in results:
                                    self.last_update_id = update["update_id"]
                                    await self.handle_update(update)
                                consecutive_errors = 0
                            else:
                                self._log(f"⚠️ Telegram API returned {resp.status_code}")
                                consecutive_errors += 1
                        except Exception as e:
                            consecutive_errors += 1
                            self._log(f"🚨 Polling error: {e}")
                            if consecutive_errors > 5:
                                self._log("🔥 Too many consecutive errors. Resetting connection...")
                                break # Break inner loop to recreate AsyncClient
                            await asyncio.sleep(5)
                        
                        await asyncio.sleep(0.5)
            except Exception as e:
                self._log(f"💀 Critical Loop Failure: {e}")
                await asyncio.sleep(10)

    async def handle_update(self, update):
        # 1. Security Check
        msg = update.get("message")
        callback = update.get("callback_query")
        
        user_id = str(msg["chat"]["id"]) if msg else str(callback["message"]["chat"]["id"])
        if user_id != str(self.chat_id):
            logger.warning(f"Unauthorized access attempt from {user_id}")
            return

        # 2. Command Route
        if msg and "text" in msg:
            text = msg["text"].lower()
            self._log(f"Received Command: {text}")
            
            # Map commands to handlers
            if text == "/status":
                asyncio.create_task(self.safe_spawn(self.cmd_status(), "Status"))
            elif text == "/farm":
                asyncio.create_task(self.safe_spawn(self.cmd_farm(), "Farm"))
            elif text == "/risk":
                asyncio.create_task(self.safe_spawn(self.cmd_risk(), "Risk"))
            elif text == "/week":
                asyncio.create_task(self.safe_spawn(self.cmd_week(), "Week"))
            elif text.startswith("/addcap"):
                asyncio.create_task(self.safe_spawn(self.cmd_addcap(text), "AddCap"))
            elif text == "/rates":
                asyncio.create_task(self.safe_spawn(self.cmd_rates(), "Rates"))
            elif text == "/pnl":
                asyncio.create_task(self.safe_spawn(self.cmd_pnl(), "PnL"))
            elif text.startswith("/trade"):
                asyncio.create_task(self.safe_spawn(self.cmd_trade_request(text), "Trade Request"))
            elif text == "/watchdog":
                asyncio.create_task(self.safe_spawn(self.cmd_watchdog(), "Watchdog Health"))
            elif text.startswith("/close_force"):
                asyncio.create_task(self.safe_spawn(self.cmd_close_force(text), "Force Close"))
            elif text.startswith("/close") and not text.startswith("/close_force"):
                asyncio.create_task(self.safe_spawn(self.cmd_close_request(text), "Close Request"))
            elif text == "/oi":
                asyncio.create_task(self.safe_spawn(self.cmd_oi(), "OI"))
            elif text == "/start":
                asyncio.create_task(self.send_message("Welcome to DNAF Operator. \nCommands: /status, /farm, /risk, /week, /addcap, /rates, /pnl, /trade, /close, /close_force"))
        
        elif callback:
            await self.handle_callback(callback)

    async def send_message(self, text, reply_markup=None):
        url = f"{self.base_url}/sendMessage"
        payload = {"chat_id": self.chat_id, "text": text, "parse_mode": "Markdown"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        
        async with httpx.AsyncClient() as client:
            await client.post(url, json=payload)

    def _farm_keyboard(self):
        return {
            "inline_keyboard": [
                [
                    {"text": "🔄 Refresh", "callback_data": "cmd|farm"},
                    {"text": "🛡️ Risk", "callback_data": "cmd|risk"},
                    {"text": "📆 Week", "callback_data": "cmd|week"},
                ],
                [
                    {"text": "📏 AddCap", "callback_data": "cmd|addcap"},
                    {"text": "📊 Status", "callback_data": "cmd|status"},
                    {"text": "🏆 Rates", "callback_data": "cmd|rates"},
                ],
            ]
        }

    def _risk_keyboard(self):
        return {
            "inline_keyboard": [
                [
                    {"text": "🔄 Refresh", "callback_data": "cmd|risk"},
                    {"text": "🧭 Farm", "callback_data": "cmd|farm"},
                    {"text": "📏 AddCap", "callback_data": "cmd|addcap"},
                ],
            ]
        }

    def _week_keyboard(self):
        return {
            "inline_keyboard": [
                [
                    {"text": "🔄 Refresh", "callback_data": "cmd|week"},
                    {"text": "🧭 Farm", "callback_data": "cmd|farm"},
                    {"text": "🛡️ Risk", "callback_data": "cmd|risk"},
                ],
            ]
        }

    async def cmd_status(self):
        try:
            # Immediate feedback
            await self.send_message("⏳ Fetching portfolio snapshot from exchanges...")
            
            # Trigger fresh audit
            await self.risk.shadow.audit_delta_neutrality()
            metrics = self.risk.get_consolidated_metrics()
            
            msg = (
                f"📊 **Portfolio Snapshot**\n"
                f"Equity: `${metrics.get('equity', 0):,.2f}`\n"
                f"Net Delta: `{metrics.get('net_delta', 0):.4f}`\n"
                f"**Net PnL**: `${metrics.get('total_pnl', 0):+.2f}`\n\n"
                f"**Active Assets**:\n"
            )
            
            positions = await self.risk.shadow.get_all_positions()
            if not positions:
                msg += "_None_"
            else:
                # Group by Asset
                assets = {}
                for p in positions:
                    a = p['asset']
                    if a not in assets: assets[a] = []
                    assets[a].append(p)
                
                for asset, legs in assets.items():
                    # Fetch age for this asset
                    age_str = "Unknown"
                    try:
                        trade_data = await self.executor.db.get_trade_by_pair(asset)
                        if trade_data and trade_data.get('timestamp'):
                            from datetime import datetime, timezone
                            entry_time = datetime.strptime(trade_data['timestamp'], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                            now = datetime.now(timezone.utc)
                            diff = now - entry_time
                            days = diff.days
                            hours = diff.seconds // 3600
                            minutes = (diff.seconds % 3600) // 60
                            
                            if days > 0:
                                age_str = f"{days}d {hours}h"
                            elif hours > 0:
                                age_str = f"{hours}h {minutes}m"
                            else:
                                age_str = f"{minutes}m"
                    except Exception as e:
                        logger.warning(f"Failed to fetch age for {asset}: {e}")

                    msg += f"📦 `{asset}` (Age: `{age_str}`):\n"
                    for p in legs:
                        unrealized = p.get('unrealized_pnl', 0)
                        realized = p.get('fees', 0)
                        net = unrealized + realized
                        mark = float(p.get('mark') or 0)
                        notional = abs(float(p.get('size') or 0) * mark)
                        
                        pnl_color = "🟢" if unrealized >= 0 else "🔴"
                        net_color = "🟢" if net >= 0 else "🔴"
                        
                        # Format funding rate (Annualized)
                        raw_rate = p.get('funding_rate', 0)
                        interval = p.get('funding_interval', 8) or 8
                        intervals_per_year = (24 / interval) * 365
                        annual_rate = raw_rate * intervals_per_year * 100
                        rate_str = f"{annual_rate:+.1f}%"
                        
                        msg += (
                            f"  • `{p['dex']}`: {p['side']} {p['size']}\n"
                            f"    Notional: `${notional:,.2f}`\n"
                            f"    UPnL: {pnl_color} `${unrealized:+,.2f}` | Fees: `${realized:+.2f}`\n"
                            f"    **Net**: {net_color} `${net:+,.2f}` | Ann: `{rate_str}`\n"
                        )
                    msg += "\n"
            
            await self.send_message(msg)
        except Exception as e:
            logger.error(f"Status command failed: {e}")
            await self.send_message(f"❌ Error fetching status: {e}")

    async def cmd_watchdog(self):
        try:
            await self.send_message("⏳ Checking manual watchdog health...")
            health = await asyncio.to_thread(collect_watchdog_health)
            await self.send_message(format_watchdog_health(health))
        except Exception as e:
            logger.error(f"Watchdog command failed: {e}")
            await self.send_message(f"❌ Error checking watchdog health: {e}")

    def _parse_money(self, value: str) -> float:
        cleaned = re.sub(r"[^0-9+.\-]", "", value)
        return float(cleaned) if cleaned else 0.0

    def _signed_ext_size(self, pos: Dict[str, Any] | None) -> float:
        if not pos:
            return 0.0
        size = abs(float(pos.get("size", 0) or 0))
        side = str(pos.get("side", "LONG")).upper()
        return -size if side in {"SHORT", "SELL"} else size

    def _signed_grvt_size(self, pos: Dict[str, Any] | None) -> float:
        if not pos:
            return 0.0
        return float(pos.get("size", 0) or 0)

    def _project_position(self, current_size: float, current_entry: float, add_size: float, mark: float) -> tuple[float, float]:
        new_size = current_size + add_size
        if abs(new_size) < 1e-12:
            return 0.0, mark

        if abs(current_size) < 1e-12:
            return new_size, mark

        if current_size * add_size >= 0:
            weighted_entry = ((abs(current_size) * current_entry) + (abs(add_size) * mark)) / (abs(current_size) + abs(add_size))
            return new_size, weighted_entry

        if abs(add_size) < abs(current_size):
            return new_size, current_entry

        return new_size, mark

    def _project_leg_risk(
        self,
        current_size: float,
        current_entry: float,
        mark: float,
        planned_notional: float,
        side: str,
        leverage: float,
    ) -> Dict[str, Any]:
        if mark <= 0:
            return {"size": 0.0, "entry": 0.0, "liq": 0.0, "distance_pct": 0.0, "side": side}

        add_abs_size = planned_notional / mark
        add_size = add_abs_size if side.upper() in {"BUY", "LONG"} else -add_abs_size
        projected_size, projected_entry = self._project_position(current_size, current_entry or mark, add_size, mark)
        projected_side = "BUY" if projected_size >= 0 else "SELL"
        projected_liq = self.risk.optimizer.estimate_liquidation_price(projected_entry, leverage, projected_side)
        distance_pct = abs(mark - projected_liq) / mark * 100 if projected_liq > 0 else 0.0
        return {
            "size": projected_size,
            "entry": projected_entry,
            "liq": projected_liq,
            "distance_pct": distance_pct,
            "side": projected_side,
        }

    def _risk_verdict(self, weakest_buffer_pct: float, projected_distance_pct: float, planned_notional: float, cap: float) -> str:
        if planned_notional > cap or projected_distance_pct < LIQ_CAUTION_THRESHOLD_PCT or weakest_buffer_pct < 35:
            return "TOO LARGE"
        if projected_distance_pct < LIQ_SAFE_THRESHOLD_PCT or weakest_buffer_pct < 45:
            return "CAUTION"
        return "SAFE"

    async def _get_live_risk_snapshot(self) -> Dict[str, Any]:
        await self.risk.shadow.audit_delta_neutrality()
        grvt_summary, ext_balance, grvt_raw, ext_pos_resp = await asyncio.gather(
            self.executor.grvt.get_account_summary(),
            self.executor.ext.get_balances(),
            self.executor.grvt.get_positions(),
            self.executor.ext.get_positions(),
        )

        ext_positions = ext_pos_resp.get("positions", []) if isinstance(ext_pos_resp, dict) else []
        grvt_equity = float(grvt_summary.get("total_equity") or 0)
        ext_equity = float(ext_balance.get("total_equity") or 0)
        grvt_maint = float(grvt_summary.get("maintenance_margin") or 0)
        grvt_buffer_pct = ((grvt_equity - grvt_maint) / grvt_equity * 100) if grvt_equity > 0 else 0.0

        ext_margin_ratio = float(ext_balance.get("data", {}).get("margin_ratio", 0) or 0)
        ext_buffer_pct = max(0.0, (1.0 - ext_margin_ratio) * 100)

        weakest_ext = None
        for pos in ext_positions:
            liq_price = float(pos.get("liquidation_price", 0) or 0)
            mark_price = float(pos.get("mark_price", 0) or 0)
            if liq_price <= 0 or mark_price <= 0:
                continue
            distance_pct = abs(mark_price - liq_price) / mark_price * 100
            symbol = pos.get("market", "").split("-")[0]
            side = str(pos.get("side", "")).upper()
            candidate = {
                "asset": symbol,
                "side": side,
                "distance_pct": distance_pct,
                "mark": mark_price,
                "liq": liq_price,
                "notional": abs(float(pos.get("size", 0) or 0) * mark_price),
            }
            if weakest_ext is None or candidate["distance_pct"] < weakest_ext["distance_pct"]:
                weakest_ext = candidate

        grvt_notional = 0.0
        for pos in grvt_raw:
            size = abs(float(pos.get("size") or 0))
            mark = float(pos.get("mark_price") or 0)
            grvt_notional += size * mark

        ext_notional = 0.0
        for pos in ext_positions:
            size = abs(float(pos.get("size") or 0))
            mark = float(pos.get("mark_price") or 0)
            ext_notional += size * mark

        weakest_platform = "GRVT" if grvt_buffer_pct <= ext_buffer_pct else "EXT"
        weakest_buffer_pct = min(grvt_buffer_pct, ext_buffer_pct)
        smaller_equity = min(grvt_equity, ext_equity)
        target_buffer_pct = 35.0
        free_buffer_usd = max(0.0, (weakest_buffer_pct - target_buffer_pct) / 100.0 * smaller_equity)
        add_notional = free_buffer_usd * DEFAULT_OPERATING_LEVERAGE

        return {
            "grvt_equity": grvt_equity,
            "ext_equity": ext_equity,
            "grvt_buffer_pct": grvt_buffer_pct,
            "ext_buffer_pct": ext_buffer_pct,
            "weakest_platform": weakest_platform,
            "weakest_buffer_pct": weakest_buffer_pct,
            "weakest_ext": weakest_ext,
            "smaller_equity": smaller_equity,
            "free_buffer_usd": free_buffer_usd,
            "add_notional": max(0.0, add_notional),
            "grvt_notional": grvt_notional,
            "ext_notional": ext_notional,
            "ext_margin_ratio": ext_margin_ratio * 100,
        }

    async def _get_farm_metrics(self) -> Dict[str, Any]:
        return await collect_farm_metrics(self.executor.grvt, self.executor.ext, include_partial=True)

    def _latest_week_join(self, report: Dict[str, Any]) -> Dict[str, Any]:
        latest = report["latest"]
        grvt = latest["grvt"]
        ext = latest["ext"]
        min_reward_value = (grvt["points"] * GRVT_POINT_FLOOR_USD) + (ext["points"] * EXT_POINT_FLOOR_USD)
        return {
            "week": latest["week"],
            "grvt": grvt,
            "ext": ext,
            "combined_volume": latest["combined_volume"],
            "combined_pnl": latest["combined_pnl"],
            "min_reward_value": min_reward_value,
            "net_floor": latest["combined_pnl"] + min_reward_value,
        }

    async def cmd_farm(self):
        await self.send_message("⏳ Building farm console...")
        try:
            report = await self._get_farm_metrics()
            metrics = self.risk.get_consolidated_metrics()
            if not metrics:
                await self.risk.shadow.audit_delta_neutrality()
                metrics = self.risk.get_consolidated_metrics()
            risk = await self._get_live_risk_snapshot()
            latest = self._latest_week_join(report)

            status = "SAFE" if risk["weakest_buffer_pct"] >= 45 else "CAUTION" if risk["weakest_buffer_pct"] >= 35 else "DO NOT ADD"
            msg = (
                f"🧭 **Farm Console**\n"
                f"Status: **{status}**\n"
                f"Equity: `${metrics.get('equity', 0):,.2f}` | Net Delta: `{metrics.get('net_delta', 0):.4f}`\n"
                f"Live PnL: `${metrics.get('total_pnl', 0):+.2f}`\n"
                f"Weakest Buffer: `{risk['weakest_platform']} {risk['weakest_buffer_pct']:.1f}%`\n\n"
                f"**Week {latest['week']}**\n"
                f"Combined Vol: `${latest['combined_volume']:,.2f}`\n"
                f"Combined PnL: `${latest['combined_pnl']:+.2f}`\n"
                f"Min Reward Floor: `${latest['min_reward_value']:.2f}`\n"
                f"Net Floor: `${latest['net_floor']:+.2f}`\n\n"
                f"10x Add Estimate: `${risk['add_notional']:,.0f}` notional\n"
                f"Use `/risk` for liquidation detail or `/addcap [asset]` for a pair-specific cap."
            )
            await self.send_message(msg, reply_markup=self._farm_keyboard())
        except Exception as e:
            logger.error(f"Farm command failed: {e}")
            await self.send_message(f"❌ Error building farm console: {e}")

    async def cmd_risk(self):
        await self.send_message("⏳ Running liquidation audit...")
        try:
            risk = await self._get_live_risk_snapshot()
            weakest_ext = risk["weakest_ext"]
            ext_line = "n/a"
            if weakest_ext:
                ext_line = (
                    f"{weakest_ext['asset']} {weakest_ext['side']} | "
                    f"Mark `${weakest_ext['mark']:.4f}` vs Liq `${weakest_ext['liq']:.4f}` | "
                    f"Dist `{weakest_ext['distance_pct']:.2f}%`"
                )

            status = "SAFE" if risk["weakest_buffer_pct"] >= 45 else "CAUTION" if risk["weakest_buffer_pct"] >= 35 else "DO NOT ADD"
            msg = (
                f"🛡️ **Risk View**\n"
                f"Status: **{status}**\n"
                f"GRVT Equity: `${risk['grvt_equity']:,.2f}` | Buffer: `{risk['grvt_buffer_pct']:.2f}%`\n"
                f"EXT Equity: `${risk['ext_equity']:,.2f}` | Buffer: `{risk['ext_buffer_pct']:.2f}%`\n"
                f"EXT Margin Ratio: `{risk['ext_margin_ratio']:.2f}%`\n"
                f"GRVT Live Notional: `${risk['grvt_notional']:,.2f}`\n"
                f"EXT Live Notional: `${risk['ext_notional']:,.2f}`\n\n"
                f"Weakest Platform: `{risk['weakest_platform']}`\n"
                f"Weakest EXT Liq: {ext_line}\n\n"
                f"10x Add Capacity: `${risk['add_notional']:,.0f}` notional before the buffer gets tight."
            )
            await self.send_message(msg, reply_markup=self._risk_keyboard())
        except Exception as e:
            logger.error(f"Risk command failed: {e}")
            await self.send_message(f"❌ Error building risk view: {e}")

    async def cmd_week(self):
        try:
            report = await self._get_farm_metrics()
            latest = self._latest_week_join(report)
            msg = (
                f"📆 **Current Week {latest['week']}**\n"
                f"GRVT: `${latest['grvt']['volume']:,.2f}` | PnL `${latest['grvt']['pnl']:+.2f}` | Pts `{latest['grvt']['points']}`\n"
                f"EXT: `${latest['ext']['volume']:,.2f}` | PnL `${latest['ext']['pnl']:+.2f}` | Pts `{latest['ext']['points']}`\n"
                f"Combined Vol: `${latest['combined_volume']:,.2f}`\n"
                f"Combined PnL: `${latest['combined_pnl']:+.2f}`\n"
                f"Min Reward Floor: `${latest['min_reward_value']:.2f}`\n"
                f"Net Floor: `${latest['net_floor']:+.2f}`"
            )
            await self.send_message(msg, reply_markup=self._week_keyboard())
        except Exception as e:
            logger.error(f"Week command failed: {e}")
            await self.send_message(f"❌ Error building week view: {e}")

    async def cmd_addcap(self, text: str):
        parts = text.split()
        asset = parts[1].upper() if len(parts) > 1 else None
        planned_notional = None
        if len(parts) > 2:
            try:
                planned_notional = float(parts[2])
            except ValueError:
                await self.send_message("Usage: `/addcap [asset] [notional]`\nExample: `/addcap xau 1000`")
                return
        try:
            risk = await self._get_live_risk_snapshot()
            est = risk["add_notional"]
            if asset:
                grvt_inst = f"{asset}_USDT_Perp"
                ext_mkt = f"{asset}-USD"
                grvt_lev, ext_lev, grvt_ticker, ext_ticker, ext_positions_raw, grvt_positions, direction = await asyncio.gather(
                    self.executor.grvt.get_leverage_limit(grvt_inst),
                    self.executor.ext.get_leverage_limit(ext_mkt),
                    self.executor.grvt.get_ticker(grvt_inst),
                    self.executor.ext.get_ticker(ext_mkt),
                    self.executor.ext.get_positions(),
                    self.executor.grvt.get_positions(),
                    self.risk.optimizer.calculate_smart_direction(grvt_inst, ext_mkt),
                )
                leverage_cap = max(1, min(grvt_lev, ext_lev))
                leverage_used = min(DEFAULT_OPERATING_LEVERAGE, float(leverage_cap))
                est = risk["free_buffer_usd"] * leverage_used
                ext_positions = ext_positions_raw.get("positions", []) if isinstance(ext_positions_raw, dict) else []
                ext_pos = next((p for p in ext_positions if p.get("market", "").split("-")[0].upper() == asset), None)
                grvt_pos = next((p for p in grvt_positions if p.get("instrument", "").split("_")[0].upper() == asset), None)

                mark = float(grvt_ticker.get("mark_price") or grvt_ticker.get("last_price") or 0)
                ext_mark = float(ext_pos.get("mark_price", 0) or 0) if ext_pos else float(ext_ticker.get("last_price") or mark)
                ext_liq = float(ext_pos.get("liquidation_price", 0) or 0) if ext_pos else 0.0
                ext_live_dist = (abs(ext_mark - ext_liq) / ext_mark * 100) if ext_mark > 0 and ext_liq > 0 else 0.0

                grvt_side = direction["grvt"]
                ext_side = direction["ext"]
                grvt_current_size = self._signed_grvt_size(grvt_pos)
                grvt_current_entry = float(grvt_pos.get("entry_price", 0) or grvt_pos.get("entry", 0) or mark) if grvt_pos else mark
                ext_current_size = self._signed_ext_size(ext_pos)
                ext_current_entry = float(ext_pos.get("open_price", 0) or ext_mark or mark) if ext_pos else (ext_mark or mark)

                if planned_notional is not None and planned_notional > 0:
                    add_size = planned_notional / mark if mark > 0 else 0.0
                    grvt_proj = self._project_leg_risk(
                        current_size=grvt_current_size,
                        current_entry=grvt_current_entry,
                        mark=mark,
                        planned_notional=planned_notional,
                        side=grvt_side,
                        leverage=leverage_used,
                    )
                    ext_proj = self._project_leg_risk(
                        current_size=ext_current_size,
                        current_entry=ext_current_entry,
                        mark=ext_mark or mark,
                        planned_notional=planned_notional,
                        side=ext_side,
                        leverage=leverage_used,
                    )
                    projected_min_dist = min(grvt_proj["distance_pct"], ext_proj["distance_pct"])
                    verdict = self._risk_verdict(
                        weakest_buffer_pct=risk["weakest_buffer_pct"],
                        projected_distance_pct=projected_min_dist,
                        planned_notional=planned_notional,
                        cap=est,
                    )
                    cap_delta = est - planned_notional
                    ext_liq_line = (
                        f"EXT liq now: `${ext_liq:,.4f}` ({ext_live_dist:.2f}% away)"
                        if ext_liq > 0
                        else "EXT liq now: `n/a`"
                    )
                    msg = (
                        f"📏 **Add Check: {asset}**\n"
                        f"Verdict: **{verdict}**\n"
                        f"Planned add notional: `${planned_notional:,.0f}`\n"
                        f"Current price: `${mark:,.4f}`\n"
                        f"Approx size: `{add_size:.6f} {asset}`\n"
                        f"Direction: `GRVT {grvt_side}` | `EXT {ext_side}`\n\n"
                        f"Projected liq room after add:\n"
                        f"GRVT `{grvt_proj['distance_pct']:.1f}%` | EXT `{ext_proj['distance_pct']:.1f}%`\n"
                        f"{ext_liq_line}\n"
                        f"Weakest buffer: `{risk['weakest_platform']} {risk['weakest_buffer_pct']:.1f}%`\n"
                        f"Cap used: `{leverage_used:.0f}x`\n"
                        f"Current cap: `${est:,.0f}`\n"
                        f"{'Headroom left' if cap_delta >= 0 else 'Over cap by'}: `${abs(cap_delta):,.0f}`"
                    )
                else:
                    ext_live_line = (
                        f"Live EXT liq: `${ext_liq:,.4f}` ({ext_live_dist:.2f}% away)\n"
                        if ext_liq > 0
                        else "Live EXT liq: `n/a`\n"
                    )
                    msg = (
                        f"📏 **Add Capacity for {asset}**\n"
                        f"Smaller-side equity: `${risk['smaller_equity']:,.2f}`\n"
                        f"Weakest buffer: `{risk['weakest_platform']} {risk['weakest_buffer_pct']:.1f}%`\n"
                        f"Current mark: `GRVT ${mark:,.4f}` | `EXT ${ext_mark or mark:,.4f}`\n"
                        f"Direction: `GRVT {grvt_side}` | `EXT {ext_side}`\n"
                        f"{ext_live_line}"
                        f"Cap used: `{leverage_used:.0f}x` (min of 10x default and pair max {leverage_cap}x)\n"
                        f"Recommended max extra notional: `${est:,.0f}`\n"
                        f"Pass a notional, e.g. `/addcap {asset.lower()} 1000`, for a pre-trade liquidation preview."
                    )
            else:
                msg = (
                    f"📏 **Add Capacity**\n"
                    f"Weakest buffer: `{risk['weakest_platform']} {risk['weakest_buffer_pct']:.1f}%`\n"
                    f"Recommended max extra notional: `${est:,.0f}`\n"
                    f"Pass `/addcap asset` for a pair cap, or `/addcap asset notional` for a pre-trade liq preview."
                )
            await self.send_message(msg, reply_markup=self._risk_keyboard())
        except Exception as e:
            logger.error(f"Addcap command failed: {e}")
            await self.send_message(f"❌ Error computing add capacity: {e}")

    async def cmd_pnl(self):
        """Generate and send PnL report for closed trades."""
        try:
            await self.send_message("📊 Generating PnL report...")
            
            # Initialize report generator
            db = self.executor.db
            grvt = self.executor.grvt
            ext = self.executor.ext
            
            generator = PnLReportGenerator(grvt, ext, db)
            report = await generator.generate_report(since_date="2026-01-14")
            
            formatted = generator.format_telegram(report)
            await self.send_message(formatted)
        except Exception as e:
            logger.error(f"PnL command failed: {e}")
            await self.send_message(f"❌ Error generating PnL report: {e}")

    async def cmd_rates(self):
        await self.send_message("🔍 Fetching best funding opportunities...")
        try:
            opps = await self.risk.optimizer.get_best_farming_pairs()
            top_10 = opps[:10]
            
            msg = "🏆 **Top Funding Opportunities (10)**\n\n"
            for o in top_10:
                # Direction label for easier reading
                dir_label = "L-GRVT / S-EXT" if o['best_direction'] == "LONG_GRVT_SHORT_EXT" else "S-GRVT / L-EXT"
                
                msg += f"• `{o['symbol']}`: **{o['max_apy']:+.1f}% APY**\n"
                msg += f"  `{dir_label}`\n"
                msg += f"  (G: {o['grvt_apy']:+.2f}% | E: {o['ext_apy']:+.2f}%)\n"
                
                g_oi_m = o.get('grvt_oi', 0) / 1_000_000
                e_oi_m = o.get('ext_oi', 0) / 1_000_000
                msg += f"  (OI → G: ${g_oi_m:.2f}M | E: ${e_oi_m:.2f}M)\n\n"
            
            msg += "_Note: (G=GRVT, E=Extended)_"
            await self.send_message(msg)
        except Exception as e:
            logger.error(f"Rates command failed: {e}")
            await self.send_message(f"❌ Failed to fetch rates: {e}")

    async def cmd_oi(self):
        """Fetches and displays top 10 Open Interest assets."""
        await self.send_message("🔍 Analyzing Open Interest across exchanges...")
        try:
            top_oi = await self.risk.optimizer.get_top_oi_assets()
            
            if not top_oi:
                await self.send_message("📭 No open interest data found.")
                return
                
            msg = "🏆 **Top 10 Altcoin Opportunities (High OI, Low Spread)**\n"
            msg += "_Excludes: BTC, ETH, SOL_\n\n"
            
            for i, data in enumerate(top_oi, 1):
                total = data['total_oi']
                grvt_part = (data['grvt_oi'] / total * 100) if total > 0 else 0
                ext_part = (data['ext_oi'] / total * 100) if total > 0 else 0
                
                msg += f"{i}. `{data['symbol']}`:\n"
                msg += f"   OI Total: **${total/1_000_000:.2f}M**\n"
                msg += f"   Spread: `{data['avg_spread_bps']:.1f} bps` | Price: `${data['price']:,.2f}`\n"
                msg += f"   APY: `G: {data.get('grvt_apy', 0):+.1f}% | E: {data.get('ext_apy', 0):+.1f}%`\n"
                msg += f"   `G: {grvt_part:.0f}% | E: {ext_part:.0f}%` (Share)\n\n"
            
            msg += "_Ranked by (OI / Spread). G=GRVT, E=Extended._"
            await self.send_message(msg)
        except Exception as e:
            logger.error(f"OI command failed: {e}")
            await self.send_message(f"❌ Failed to fetch Open Interest: {e}")

    async def cmd_trade_request(self, text):
        parts = text.split()
        if len(parts) < 3:
            await self.send_message("Usage: `/trade [ASSET] [USD_SIZE]`\nExample: `/trade btc 1000`")
            return
        
        asset = parts[1].upper()
        size_usd = float(parts[2])
        
        await self.send_message(f"⌛ Analyzing {asset}...")
        
        try:
            grvt_inst = f"{asset}_USDT_Perp"
            ext_mkt = f"{asset}-USD"
            
            # Use optimizer to find best direction
            decision = await self.risk.optimizer.calculate_smart_direction(grvt_inst, ext_mkt)
            direction = "LONG_GRVT_SHORT_EXT" if decision['grvt'] == "BUY" else "SHORT_GRVT_LONG_EXT"
            net_apy = decision['yield'] * 24 * 365 * 100
            daily_profit = (size_usd * (decision['yield'] * 24))
            current_leverage = await self.executor.ext.get_current_leverage(ext_mkt)
            max_leverage = await self.executor.ext.get_leverage_limit(ext_mkt)
            leverage_options = [lev for lev in TRADE_LEVERAGE_OPTIONS if lev <= max_leverage]
            if max_leverage not in leverage_options:
                leverage_options.append(max_leverage)
            leverage_options = sorted(set(leverage_options))

            buttons = []
            row = []
            for lev in leverage_options:
                label = f"{lev}x"
                if current_leverage == lev:
                    label = f"✅ {label}"
                row.append({
                    "text": label,
                    "callback_data": f"trade_lev|{asset}|{size_usd}|{direction}|{lev}",
                })
                if len(row) == 3:
                    buttons.append(row)
                    row = []
            if row:
                buttons.append(row)
            buttons.append([{"text": "❌ CANCEL", "callback_data": "cancel"}])
            markup = {"inline_keyboard": buttons}
            
            msg = (
                f"🚀 **Prepare Atomic Trade**\n"
                f"Asset: `{asset}`\n"
                f"Size: `${size_usd:,.0f}`\n\n"
                f"Direction: `{direction.replace('_', ' ')}`\n"
                f"Net APY: `+{net_apy:.1f}%`\n"
                f"Est. Daily: `+${daily_profit:.2f}`\n"
                f"EXT Leverage: current `{current_leverage or 'unknown'}x` | max `{max_leverage}x`\n\n"
                f"Choose Extended leverage for `{ext_mkt}`:"
            )
            await self.send_message(msg, reply_markup=markup)
        except Exception as e:
            await self.send_message(f"❌ Analysis failed for {asset}: {e}")

    async def cmd_close_request(self, text):
        parts = text.split()
        if len(parts) < 2:
            await self.send_message("Usage: `/close [ASSET]`\nExample: `/close bera`")
            return
        
        asset = parts[1].upper()
        markup = {
            "inline_keyboard": [[
                {"text": "💀 MARKET (FAST)", "callback_data": f"exec_close|{asset}|market"},
                {"text": "💎 MAKER (FREE)", "callback_data": f"exec_close|{asset}|maker"},
                {"text": "❌ CANCEL", "callback_data": "cancel"}
            ]]
        }
        await self.send_message(f"🚨 **Confirm Unwind** for `{asset}`?", reply_markup=markup)

    async def cmd_close_force(self, text):
        """Emergency close with maximum slippage (3%). Skips tiered escalation."""
        parts = text.split()
        if len(parts) < 2:
            await self.send_message("Usage: `/close_force [ASSET]`\nExample: `/close_force bera`")
            return
        
        asset = parts[1].upper()
        
        await self.send_message(f"⚠️ **FORCE CLOSING** `{asset}` with 3% max slippage...")
        
        try:
            # Fetch current positions
            positions = await self.risk.shadow.get_all_positions()
            targets = [p for p in positions if p['asset'] == asset]
            
            if not targets:
                await self.send_message(f"❌ No open positions for {asset}")
                return
            
            # Execute with force slippage
            result = await self.executor.execute_hardened_unwind(
                target_asset=asset,
                maker_mode=False,
                positions_data=positions,
                force_slippage=0.03  # 3% max slippage
            )
            
            if result and result.get('circuit_breaker'):
                await self.send_message(
                    f"🚨 **FORCE CLOSE FAILED** for {asset}\n\n"
                    f"Even 3% slippage wasn't enough. Manual intervention required.\n"
                    f"Check exchange UI directly."
                )
            else:
                await self.send_message(f"✅ **FORCE CLOSE COMPLETE** for {asset}")
                
        except Exception as e:
            logger.error(f"Force close failed: {e}")
            await self.send_message(f"❌ Force close failed: {e}")


    async def safe_spawn(self, task_coro, description: str):
        """Spawns a task and monitors it for exceptions, notifying the user on failure."""
        try:
            await task_coro
        except Exception as e:
            logger.error(f"🔥 Task '{description}' failed: {e}", exc_info=True)
            await self.send_message(f"🔥 **Fatal Error** during `{description}`:\n`{str(e)}`")

    async def handle_callback(self, callback):
        data = callback["data"]
        chat_id = callback["message"]["chat"]["id"]
        
        if data == "cancel":
            await self.send_message("Action cancelled.")
        elif data.startswith("exec_trade"):
            parts = data.split("|")
            _, asset, size, direction = parts[:4]
            leverage = int(parts[4]) if len(parts) > 4 else None
            lev_msg = f"\nEXT Leverage: `{leverage}x`" if leverage else ""
            await self.send_message(
                f"⚡ Executing Atomic {asset} Trade...\n"
                f"Direction: `{direction.replace('_', ' ')}`{lev_msg}"
            )
            asyncio.create_task(self.safe_spawn(
                self.execute_trade_with_leverage(asset, float(size), direction, leverage),
                f"{asset} Trade"
            ))
        elif data.startswith("trade_lev"):
            _, asset, size, direction, leverage = data.split("|")
            leverage = int(leverage)
            markup = {
                "inline_keyboard": [[
                    {"text": "✅ CONFIRM TRADE", "callback_data": f"exec_trade|{asset}|{size}|{direction}|{leverage}"},
                    {"text": "❌ CANCEL", "callback_data": "cancel"}
                ]]
            }
            await self.send_message(
                f"🚀 **Confirm Atomic Trade**\n"
                f"Asset: `{asset}`\n"
                f"Size: `${float(size):,.0f}`\n\n"
                f"Direction: `{direction.replace('_', ' ')}`\n"
                f"EXT Leverage: `{leverage}x`",
                reply_markup=markup,
            )
        
        elif data.startswith("exec_close"):
            _, asset, mode = data.split("|")
            maker_mode = (mode == "maker")
            await self.send_message(f"🚨 Initiating Unwind for {asset}...")
            asyncio.create_task(self.safe_spawn(
                self.execute_bot_unwind(asset, maker_mode),
                f"{asset} Unwind"
            ))
        elif data.startswith("cmd|"):
            _, command = data.split("|", 1)
            if command == "farm":
                asyncio.create_task(self.safe_spawn(self.cmd_farm(), "Farm"))
            elif command == "risk":
                asyncio.create_task(self.safe_spawn(self.cmd_risk(), "Risk"))
            elif command == "week":
                asyncio.create_task(self.safe_spawn(self.cmd_week(), "Week"))
            elif command == "addcap":
                asyncio.create_task(self.safe_spawn(self.cmd_addcap("/addcap"), "AddCap"))
            elif command == "status":
                asyncio.create_task(self.safe_spawn(self.cmd_status(), "Status"))
            elif command == "rates":
                asyncio.create_task(self.safe_spawn(self.cmd_rates(), "Rates"))
        
        # Answer callback to remove spinner
        await self.answer_callback(callback['id'])

    async def execute_bot_unwind(self, asset: str, maker_mode: bool):
        """Wrapper to handle unwind completion and notification for the bot."""
        try:
            # 1. Get fresh snapshot
            pos_snapshot = await self.risk.shadow.get_all_positions()
            
            # 2. Execute
            res = await self.executor.execute_hardened_unwind(
                asset, 
                maker_mode=maker_mode, 
                positions_data=pos_snapshot
            )
            if not res:
                await self.send_message(f"❌ Unwind failed for {asset}. Check status.")
                return
            
            # 3. Verification & Notification
            # Wait a few more seconds for the indexer to fully clear
            await asyncio.sleep(2)
            await self.risk.shadow.audit_delta_neutrality()
            remaining = await self.risk.shadow.get_all_positions()
            
            is_clear = not any(p['asset'] == asset for p in remaining)
            
            if is_clear:
                await self.send_message(f"✅ **UNWIND COMPLETE**: {asset} positions cleared successfully.")
            else:
                await self.executor.db.update_trade_status(
                    res["trade_id"],
                    "CLOSE_INCOMPLETE",
                    ext_order_id=res.get("ext_id"),
                    error_message="POSITIONS_STILL_VISIBLE_AFTER_UNWIND",
                )
                await self.send_message(f"⚠️ **UNWIND PARTIAL**: {asset} positions still visible. Please check `/status`.")
                
        except Exception as e:
            logger.error(f"Bot Unwind Error: {e}")
            if 'res' in locals() and res and res.get("trade_id"):
                await self.executor.db.update_trade_status(
                    res["trade_id"],
                    "VERIFY_FAILED",
                    ext_order_id=res.get("ext_id"),
                    error_message=str(e),
                )
            await self.send_message(f"🔥 Error during {asset} unwind: {e}")

    async def execute_trade_with_leverage(
        self,
        asset: str,
        size_usd: float,
        direction: str,
        leverage: Optional[int],
    ):
        if leverage is not None:
            ext_market = f"{asset}-USD"
            current_leverage = await self.executor.ext.get_current_leverage(ext_market)
            if current_leverage != leverage:
                await self.send_message(
                    f"🛠 Setting Extended leverage for `{ext_market}` to `{leverage}x`..."
                )
                await self.executor.ext.update_leverage(ext_market, leverage)
        await self.executor.execute_atomic_trade(asset, size_usd, direction)

    async def answer_callback(self, callback_id: str):
        url = f"{self.base_url}/answerCallbackQuery?callback_query_id={callback_id}"
        async with httpx.AsyncClient() as client:
            await client.get(url)
