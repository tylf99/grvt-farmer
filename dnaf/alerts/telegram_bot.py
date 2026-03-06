import asyncio
import logging
import httpx
import time
from typing import Optional, Dict, List
from dnaf.config import settings
from dnaf.reports.pnl_report import PnLReportGenerator

logger = logging.getLogger(__name__)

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
        asyncio.create_task(self.poll_loop())

    async def setup_commands(self):
        """Registers commands with Telegram for the Menu button."""
        url = f"{self.base_url}/setMyCommands"
        commands = [
            {"command": "status", "description": "Unified Portfolio View (Equity, Delta, PnL)"},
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
            elif text == "/rates":
                asyncio.create_task(self.safe_spawn(self.cmd_rates(), "Rates"))
            elif text == "/pnl":
                asyncio.create_task(self.safe_spawn(self.cmd_pnl(), "PnL"))
            elif text.startswith("/trade"):
                asyncio.create_task(self.safe_spawn(self.cmd_trade_request(text), "Trade Request"))
            elif text.startswith("/close_force"):
                asyncio.create_task(self.safe_spawn(self.cmd_close_force(text), "Force Close"))
            elif text.startswith("/close") and not text.startswith("/close_force"):
                asyncio.create_task(self.safe_spawn(self.cmd_close_request(text), "Close Request"))
            elif text == "/oi":
                asyncio.create_task(self.safe_spawn(self.cmd_oi(), "OI"))
            elif text == "/start":
                asyncio.create_task(self.send_message("Welcome to DNAF Operator. \nCommands: /status, /rates, /pnl, /trade, /close, /close_force"))
        
        elif callback:
            await self.handle_callback(callback)

    async def send_message(self, text, reply_markup=None):
        url = f"{self.base_url}/sendMessage"
        payload = {"chat_id": self.chat_id, "text": text, "parse_mode": "Markdown"}
        if reply_markup:
            payload["reply_markup"] = reply_markup
        
        async with httpx.AsyncClient() as client:
            await client.post(url, json=payload)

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
                            f"    UPnL: {pnl_color} `${unrealized:+,.2f}` | Fees: `${realized:+.2f}`\n"
                            f"    **Net**: {net_color} `${net:+,.2f}` | Ann: `{rate_str}`\n"
                        )
                    msg += "\n"
            
            await self.send_message(msg)
        except Exception as e:
            logger.error(f"Status command failed: {e}")
            await self.send_message(f"❌ Error fetching status: {e}")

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
            
            markup = {
                "inline_keyboard": [[
                    {"text": "✅ CONFIRM TRADE", "callback_data": f"exec_trade|{asset}|{size_usd}|{direction}"},
                    {"text": "❌ CANCEL", "callback_data": "cancel"}
                ]]
            }
            
            msg = (
                f"🚀 **Confirm Atomic Trade**\n"
                f"Asset: `{asset}`\n"
                f"Size: `${size_usd:,.0f}`\n\n"
                f"Direction: `{direction.replace('_', ' ')}`\n"
                f"Net APY: `+{net_apy:.1f}%`\n"
                f"Est. Daily: `+${daily_profit:.2f}`"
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
            _, asset, size, direction = data.split("|")
            await self.send_message(f"⚡ Executing Atomic {asset} Trade...\nDirection: `{direction.replace('_', ' ')}`")
            asyncio.create_task(self.safe_spawn(
                self.executor.execute_atomic_trade(asset, float(size), direction),
                f"{asset} Trade"
            ))
        
        elif data.startswith("exec_close"):
            _, asset, mode = data.split("|")
            maker_mode = (mode == "maker")
            await self.send_message(f"🚨 Initiating Unwind for {asset}...")
            asyncio.create_task(self.safe_spawn(
                self.execute_bot_unwind(asset, maker_mode),
                f"{asset} Unwind"
            ))
        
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
                await self.send_message(f"⚠️ **UNWIND PARTIAL**: {asset} positions still visible. Please check `/status`.")
                
        except Exception as e:
            logger.error(f"Bot Unwind Error: {e}")
            await self.send_message(f"🔥 Error during {asset} unwind: {e}")

    async def answer_callback(self, callback_id: str):
        url = f"{self.base_url}/answerCallbackQuery?callback_query_id={callback_id}"
        async with httpx.AsyncClient() as client:
            await client.get(url)
