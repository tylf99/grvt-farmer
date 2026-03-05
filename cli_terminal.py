from textual.app import App, ComposeResult
from textual.containers import Grid, Container, Vertical, Horizontal
from textual.widgets import Header, Footer, Static, Button, DataTable, Digits, Log, Markdown, TabbedContent, TabPane
from textual.reactive import reactive
from textual.binding import Binding
from decimal import Decimal
import asyncio
import time
from datetime import datetime, timedelta, timezone
from dnaf.auth.grvt import GRVTAuth
from dnaf.connectors.grvt_client import GRVTClient
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from dnaf.storage.db import TradeLogger
from dnaf.alerts.telegram import TelegramAlerts
from dnaf.alerts.telegram_bot import TelegramBot
from dnaf.monitor.risk import RiskConsolidator
from dnaf.ui.cli_unwind import UnwindVerifyDialog
from dnaf.core.execution import ExecutionManager

class MetricsWidget(Static):
    """Displays equity and delta metrics."""
    equity = reactive("Loading...")
    delta = reactive(0.0)
    upl = reactive(0.0)
    risk_status = reactive("OK")
    
    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Digits(self.equity, id="equity_display")
            yield Static(" | Net Delta: ", classes="label")
            yield Digits(str(self.delta), id="delta_display")
            yield Static(" | UPL: ", classes="label")
            yield Digits(str(self.upl), id="upl_display")
            yield Static(" | Risk: ", classes="label")
            yield Static(self.risk_status, id="risk_display")

    def watch_upl(self, upl: float):
        try:
            display = self.query_one("#upl_display", Digits)
            display.update(f"${upl:+.2f}")
            display.styles.color = "green" if upl >= 0 else "red"
        except:
            pass

    def watch_delta(self, delta: float):
        try:
            display = self.query_one("#delta_display", Digits)
            display.update(f"{delta:.4f}")
            display.styles.color = "red" if abs(delta) > 0.001 else "green"
        except:
            pass
            
    def watch_risk_status(self, status: str):
        try:
            display = self.query_one("#risk_display", Static)
            display.update(status)
            if status == "CRITICAL":
                display.styles.color = "red"
                display.styles.text_style = "bold blink"
            elif status == "WARNING":
                display.styles.color = "yellow"
            else:
                display.styles.color = "green"
        except:
            pass

class LiveTicker(Static):
    """Streaming price/equity display."""
    price = reactive(0.0)
    asset = reactive("ETH")
    total_equity = reactive(0.0)
    grvt_equity = reactive(0.0)
    ext_equity = reactive(0.0)
    
    def render(self) -> str:
        if self.total_equity > 0:
            return f"Total Equity: ${self.total_equity:,.2f} (G: ${self.grvt_equity:,.2f} | E: ${self.ext_equity:,.2f})"
        return f"{self.asset} Price: ${self.price:,.2f}"

from dnaf.ui.cli_monitor import MonitorScreen
from dnaf.ui.cli_trade import TradeDialog

class PositionsTable(DataTable):
    """Live positions view."""
    def on_mount(self) -> None:
        self.cursor_type = "row"
        self.add_column("Pair", key="Pair", width=12)
        self.add_column("Side", key="Side", width=6)
        self.add_column("Size", key="Size", width=10)
        self.add_column("Entry", key="Entry", width=12)
        self.add_column("Mark", key="Mark", width=12)
        self.add_column("PnL", key="PnL", width=10)
        self.add_column("Fees/Fund", key="Fees", width=12)
        self.add_column("Net PnL", key="Net PnL", width=12)
        self.add_column("Funding", key="Funding", width=10)
        self.add_column("Net APY", key="Net APY", width=10)
        self.add_column("Liq Px", key="Liq Px", width=12)

class HistoryTable(DataTable):
    """Past trades view from DB."""
    def on_mount(self) -> None:
        self.cursor_type = "row"
        self.add_column("Time", key="Time", width=10)
        self.add_column("Pair", key="Pair", width=10)
        self.add_column("Side", key="Side", width=6)
        self.add_column("Size", key="Size", width=8)
        self.add_column("Status", key="Status", width=10)
        self.add_column("Net Delta", key="Net Delta", width=10)

class DNAFTerminal(App):
    CSS = """
    Screen {
        layout: vertical;
    }
    /* Global Metrics Bar */
    #metrics {
        height: 3;
        background: $surface;
        border-bottom: solid $accent;
        content-align: center middle;
        dock: top;
    }
    
    /* Tabs Layout */
    TabbedContent {
        height: 1fr;
    }
    ContentSwitcher {
        height: 1fr;
    }
    TabPane {
        height: 1fr;
        layout: vertical; /* Ensure vertical stacking */
    }

    /* Dashboard Tab */
    #ticker {
        height: 1;
        background: $surface-darken-1;
        color: $text-muted;
        text-align: center;
    }
    #positions_table {
        height: 1fr;
        background: $surface;
        border: vkey $accent; /* cleaner border */
    }

    /* Logs/History Tabs */
    #system_log {
        height: 1fr;
        background: $surface; 
        border: vkey $accent;
    }
    #history_table {
        height: 1fr;
    }

    /* Widget Internals */
    .label {
        color: $text-muted;
        text-align: center;
    }
    Digits {
        text-align: center;
        width: 1fr;
    }
    """
    
    # Internal frequency counters
    _refresh_counter = 0
    _last_funding_data = [] # Cache for funding history
    
    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("r", "refresh_data", "Refresh Data"),
        Binding("space", "toggle_stream", "Pause Stream"),
        Binding("c", "close_selected", "Close Position"),
        Binding("m", "push_screen('monitor')", "Monitor"),
        Binding("o", "open_trade_dialog", "Open Trade")
    ]
    
    SCREENS = {
        "monitor": MonitorScreen,
        "trade": TradeDialog,
        "unwind_verify": UnwindVerifyDialog
    }


    # ...

    LOG_FILE = "/tmp/dnaf_terminal.log"

    def log_msg(self, msg: str):
        try:
            timestamp = datetime.now().strftime('%H:%M:%S')
            log_line = f"[{timestamp}] {msg}"
            log = self.query_one("#system_log", Log)
            log.write_line(log_line)
            
            # Persistent file logging for VPS debugging
            import os
            # Ensure we use an absolute path for the log file
            log_path = "/tmp/dnaf_terminal.log"
            with open(log_path, "a") as f:
                f.write(log_line + "\n")
        except Exception:
            # Fallback if widget not ready or file write fails
            pass

    async def action_close_selected(self):
        """Identifies selected asset and triggers pre-flight check dialog."""
        try:
            table = self.query_one("#positions_table", PositionsTable)
            if table.row_count == 0: return

            row_key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key
            pid = row_key.value
            
            # Identify Target Asset
            selected_pos = next((p for p in self.positions_data if p['id'] == pid), None)
            if not selected_pos:
                self.log_msg("❌ Position data not found for selected row.")
                return
                
            target_asset = selected_pos['asset']
            
            # Push the Pre-flight Check Dialog
            self.push_screen(
                UnwindVerifyDialog(target_asset, self.grvt, self.ext),
                lambda confirmed: asyncio.create_task(self.on_unwind_confirm(confirmed, target_asset))
            )

        except Exception as e:
            self.log_msg(f"❌ Unwind Trigger Failed: {e}")

    async def on_unwind_confirm(self, result: dict | None, target_asset: str):
        """Callback from verify dialog to execute the actual unwind."""
        if result and result.get("confirmed"):
            maker_mode = result.get("maker_mode", False)
            force = result.get("force", False)
            # Use shared executor
            asyncio.create_task(self.execute_terminal_unwind(target_asset, maker_mode, force))
        else:
            self.log_msg(f"Aborted unwind for {target_asset}")

    async def execute_terminal_unwind(self, target_asset: str, maker_mode: bool = False, force: bool = False):
        """TUI-specific wrapper for the shared unwind logic (adds verification loop)."""
        try:
            # Force mode uses max allowed slippage in engine (1%)
            force_slippage = 0.01 if force else None
            
            res = await self.executor.execute_hardened_unwind(
                target_asset, 
                maker_mode=maker_mode, 
                positions_data=self.positions_data,
                force_slippage=force_slippage
            )
            if not res: return
            
            trade_id = res['trade_id']
            close_size = res['close_size']
            p_grvt_exit = res['grvt_exit']
            p_ext_exit = res['ext_exit']
            ext_id = res['ext_id']
            net_delta = float(close_size) * (p_grvt_exit - p_ext_exit)

            # --- PESSIMISTIC VERIFICATION (TUI side) ---
            try:
                await self.action_refresh_data()
                remaining = [p for p in self.positions_data if p['asset'] == target_asset]
                
                if not remaining:
                    await self.db.update_trade_status(trade_id, "COMPLETE", ext_order_id=ext_id)
                    await self.db.update_trade_size(trade_id, float(close_size))
                    await self.db.finalize_unwind(trade_id, net_delta, p_grvt_exit, p_ext_exit)
                    self.log_msg(f"✅ **MANUAL CLOSE CONFIRMED**: {target_asset} positions cleared.")
                else:
                    await self.db.update_trade_status(trade_id, "CLOSE_INCOMPLETE", ext_order_id=ext_id)
                    self.log_msg(f"⚠️ **CLOSE INCOMPLETE**: {target_asset} positions still visible!")
            except Exception as ve:
                self.log_msg(f"🚨 **UNWIND UNCERTAIN**: Verification failed ({ve})")
                await self.db.update_trade_status(trade_id, "VERIFY_FAILED", ext_order_id=ext_id)
            
            await self.action_refresh_history()
            
        except Exception as e:
            self.log_msg(f"❌ Unwind Logic Failed: {e}")

    def action_open_trade_dialog(self):
        self.push_screen(TradeDialog(), self.on_trade_input)

    async def on_trade_input(self, result: dict | None):
        if not result: return
        
        asset = result.get("asset")
        size_usd = result.get("size_usd")
        
        self.log_msg(f"Initiating Trade: {asset} for ${size_usd}...")
        
        # Determine Direction based on Net APY
        # We need to fetch rates first or use cached. 
        # For safety/accuracy, let's fetch fresh rates for this asset.
        
        try:
            g_sym = f"{asset}_USDT_Perp"
            e_sym = f"{asset}-USD"
            
            self.log_msg("  > Determining best specific direction...")
            g_data = await self.grvt.get_funding_rate(g_sym)
            e_rate = await self.ext.get_funding_rate(e_sym)
            
            # Net APY for Long GRVT / Short Ext:
            # If Net > 0: Auto-Trade THIS direction.
            # If Net < 0: Trade OPPOSITE (Short GRVT / Long Ext).
            
            if g_data:
                g_val = float(g_data.get('rate', 0))
                g_interval = int(g_data.get('interval', 8))
                g_apy = g_val * (24 / g_interval) * 365 * 100
            else:
                g_apy = 0
                
            e_apy = float(e_rate) * 24 * 365 * 100
            
            # Scenario A: Long GRVT / Short Ext
            # Net = Receive Ext (e_rate) - Pay GRVT (g_rate)  (assuming rates are positive for longs paying shorts)
            net_a = e_apy - g_apy
            
            if net_a >= 0:
                direction = "LONG_GRVT_SHORT_EXT"
                self.log_msg(f"  > Direction: LONG GRVT / SHORT EXT (Net APY: {net_a:.2f}%)")
            else:
                direction = "SHORT_GRVT_LONG_EXT"
                # If we invert: Short GRVT (Receive g_apy) / Long Ext (Pay e_apy)
                # Net = g_apy - e_apy
                net_b = g_apy - e_apy
                self.log_msg(f"  > Direction: SHORT GRVT / LONG EXT (Net APY: {net_b:.2f}%)")

            # Execute Atomic
            asyncio.create_task(self.execute_atomic_trade(asset, size_usd, direction))
            
        except Exception as e:
            self.log_msg(f"❌ Analysis Failed: {e}")

    async def execute_atomic_trade(self, asset: str, size_usd: float, direction: str):
        """Delegates atomic trade execution to the shared ExecutionManager."""
        await self.executor.execute_atomic_trade(asset, size_usd, direction)
        await self.action_refresh_data()
        await self.action_refresh_history()

    async def _fetch_position_age(self, asset: str) -> float:
        """
        Fallback logic to determine the age of a position by querying 
        trade history directly from the exchanges if it's not in the DB.
        Returns the age in hours.
        """
        # 1. Check the cache first 
        if asset in self.position_age_cache:
            opened_at = self.position_age_cache[asset]
            return (datetime.now(timezone.utc) - opened_at).total_seconds() / 3600
        
        opened_at_candidates = []
        
        # 2. Try fetching from GRVT 
        try:
            grvt_inst = f"{asset}_USDT_Perp"
            g_trades = await self.grvt.get_trades(grvt_inst, limit=50)
            if g_trades:
                for t in g_trades:
                    ts_raw = t.get('timestamp') or getattr(t, 'timestamp', None)
                    if ts_raw:
                        try:
                            ts_sec = int(str(ts_raw)[:10]) # Get seconds
                            opened_at_candidates.append(datetime.fromtimestamp(ts_sec, tz=timezone.utc))
                        except (ValueError, TypeError):
                            pass
        except Exception as e:
            self.log_msg(f"Fallback GRVT History Error for {asset}: {e}")

        # 3. Try fetching from Extended
        try:
            e_mkt = f"{asset}-USD"
            e_trades = await self.ext.get_trades(e_mkt, limit=50)
            if e_trades:
                for t in e_trades:
                    # EXT uses created_time (ms)
                    ts_raw = t.get('created_time') or getattr(t, 'created_time', None)
                    if ts_raw:
                        try:
                            ts_sec = int(str(ts_raw)[:10])
                            opened_at_candidates.append(datetime.fromtimestamp(ts_sec, tz=timezone.utc))
                        except (ValueError, TypeError):
                            pass
        except Exception as e:
            self.log_msg(f"Fallback EXT History Error for {asset}: {e}")
            
        if opened_at_candidates:
            # Sort timestamps descending (newest first)
            opened_at_candidates.sort(reverse=True)
            
            # Find the oldest trade in the current "continuous" block
            # We assume a gap of > 48 hours indicates a different historical position
            current_open = opened_at_candidates[0]
            for i in range(1, len(opened_at_candidates)):
                gap = (opened_at_candidates[i-1] - opened_at_candidates[i]).total_seconds()
                if gap > 86400 * 2: # 48 hours gap
                    break
                current_open = opened_at_candidates[i]
                
            self.position_age_cache[asset] = current_open
            age_h = (datetime.now(timezone.utc) - current_open).total_seconds() / 3600
            self.log_msg(f"⏳ Derived {asset} age from API history: {age_h:.1f}h")
            return age_h
            
        # 4. If nothing works, cache current time
        self.log_msg(f"⚠️ Could not determine age for {asset} from history API.")
        self.position_age_cache[asset] = datetime.now(timezone.utc)
        return 0.0

    def compose(self) -> ComposeResult:
        yield Header()
        yield MetricsWidget(id="metrics")
        with TabbedContent(initial="dashboard"):
            with TabPane("Dashboard", id="dashboard"):
                yield LiveTicker(id="ticker")
                yield PositionsTable(id="positions_table") 
            with TabPane("Logs", id="logs"):
                yield Log(id="system_log")
            with TabPane("History", id="history"):
                yield HistoryTable(id="history_table")
        yield Footer()

    async def on_mount(self) -> None:
        self.set_timer(0.5, self.startup_sequence)

    async def startup_sequence(self):
        try:
            self.log_msg("🚀 DNAF Pro Terminal Initializing...")
            self.is_paused = False
            self.clients_ready = False
            self.positions_data = [] # Stores active positions
            self.position_age_cache = {} # Cache for manual/orphaned trades {asset: datetime}
            self.telegram = TelegramAlerts() # Init Alerts
            self.db = TradeLogger() # Init Local DB
            await self.db.init_db()

            # 1. Basic Connectors
            self.grvt = GRVTClient(GRVTAuth())
            self.ext = ExtendedClient(ExtendedAuth())
            self.clients_ready = True
            self.log_msg("✅ Connected to DEXs")

            # 2. Shared Managers
            self.executor = ExecutionManager(self.grvt, self.ext, self.db, self.telegram)
            self.executor.set_logger(self.log_msg)
            self.risk = RiskConsolidator(self.grvt, self.ext, self.db, self.telegram)
            self.risk.set_logger(self.log_msg)
            
            # Bridge the gap: Executor needs to tell Risk to silence during settlement
            self.executor.set_risk_manager(self.risk)

            # 3. Start Data streams
            await self.init_clients() # Now only starts streams
            
            # 4. Remote Operator (Telegram Bot)
            self.tg_bot = TelegramBot(self.executor, self.risk)
            self.tg_bot.set_logger(self.log_msg)
            asyncio.create_task(self.tg_bot.start())

            self.set_interval(5.0, self.update_active_positions)
            await self.action_refresh_history()

            # 5. Background Intelligence Loops
            asyncio.create_task(self.risk.run_loops())
            self.log_msg("✅ V3 Risk Consolidator Intelligence Active.")
        except Exception as e:
            self.exit(message=f"CRITICAL STARTUP ERROR: {e}")

    async def action_refresh_history(self):
        """Reloads trade history from DB to the table."""
        try:
            trades = await self.db.get_trades(limit=50)
            self.log_msg(f"📊 Loaded {len(trades)} trades from history.")
            table = self.query_one("#history_table", DataTable)
            table.clear()
            for t in trades:
                # Colorize side
                side_color = "green" if t.get('side') == "BUY" else "red"
                status_color = "green" if t.get('status') == "COMPLETE" else "yellow"
                
                # Safe access for formatting
                net_delta = t.get('net_delta') or 0.0
                
                table.add_row(
                    str(t.get('timestamp', '')),
                    str(t.get('pair', '')),
                    f"[{side_color}]{t.get('side', '')}[/{side_color}]",
                    f"{t.get('size', 0)}",
                    f"[{status_color}]{t.get('status', '')}[/{status_color}]",
                    f"{net_delta:.4f}"
                )
        except Exception as e:
            self.log_msg(f"Failed to load history: {e}")

    async def funding_polling_loop(self):
        """Interval-based poll for Lite Funding API."""
        while True:
            try:
                if hasattr(self, 'grvt'):
                    await self.grvt.fetch_lite_funding_rates()
                await asyncio.sleep(10) # 10s resolution
            except Exception as e:
                self.log_msg(f"⚠️ Funding Poller Error: {e}")
                await asyncio.sleep(30)

    async def init_clients(self):
        try:
            # Start Funding Poller (Lite REST API)
            # Fetch once immediately to populate cache
            await self.grvt.fetch_lite_funding_rates()
            asyncio.create_task(self.funding_polling_loop())
            self.log_msg("✅ Lite Funding Poller Active")
            
            # Start Price Stream (Background Poller)
            # Default to majors initially so Monitor has something
            initial_instruments = ["BTC_USDT_Perp", "ETH_USDT_Perp", "SOL_USDT_Perp"] 
            await self.grvt.stream_manager.start(initial_instruments)
            self.log_msg(f"✅ Price Stream Started ({len(initial_instruments)} pairs)")

            await self.update_active_positions()
        except Exception as e:
            self.log_msg(f"❌ Connection Error: {e}")
            raise e # Create visibility for startup crash

    async def action_refresh_data(self):
        # Trigger stream update if needed
        # (The stream runs in background, but we can verify it's alive)
        if hasattr(self, 'grvt') and not self.grvt.stream_manager._running:
             await self.grvt.stream_manager.start([])
        await self.update_active_positions()

    async def update_active_positions(self):
        if not self.clients_ready or self.is_paused: return
        
        try:
            # Fetch GRVT Positions
            # self.log_msg("DEBUG: Refreshing positions...")
            g_pos_task = asyncio.create_task(self.grvt.get_positions())
            e_pos_task = asyncio.create_task(self.ext.get_positions()) 
            g_sum_task = asyncio.create_task(self.grvt.get_account_summary())
            e_bal_task = asyncio.create_task(self.ext.get_balances())
            # Diagnostic: Ensure table exists before fetch
            table = self.query_one("#positions_table", PositionsTable)
            
            g_pos = await g_pos_task
            e_pos_resp = await e_pos_task
            g_summary = await g_sum_task
            e_bal = await e_bal_task
            
            e_pos = e_pos_resp.get("positions", [])
            
            table = self.query_one("#positions_table", PositionsTable)
            
            # Temporary list to track current active positions
            current_ids = set()
            new_positions_data = [] # Rebuild state
            
            total_upl = 0.0
            total_delta = 0.0
            
            # Update Topbar Equity
            try:
                # Robust casting for both Decimal (SDK) and None (API Error)
                g_eq_raw = g_summary.get('total_equity', 0)
                e_eq_raw = e_bal.get('total_equity', 0)
                
                g_eq = float(g_eq_raw or 0)
                e_eq = float(e_eq_raw or 0)
                
                ticker_widget = self.query_one("#ticker", LiveTicker)
                ticker_widget.total_equity = g_eq + e_eq
                ticker_widget.grvt_equity = g_eq
                ticker_widget.ext_equity = e_eq
            except Exception as eq_err:
                self.log_msg(f"Topbar Refresh Warning: {eq_err}")


            # --- PROCESS GRVT ---
            for p in g_pos:
                try:
                    raw_inst = p.get('instrument', 'ETH_USDT_Perp')
                    # Robust split for various formats (WLFI_USDT_Perp or WLFI-USDT)
                    asset = raw_inst.replace('-', '_').split('_')[0]
                    raw_size = float(p.get('size') or 0)
                    if raw_size == 0: continue
                    
                    side = "LONG"
                    if raw_size < 0: side = "SHORT"
                    size = abs(raw_size)
                    
                    # Direct API values - CAST SAFELY
                    entry = float(p.get('entry_price') or 0)
                    mark = float(p.get('mark_price') or 0)
                    pnl = float(p.get('unrealized_pnl') or 0)
                    # Combined Fees: Trading Fees (cumulative) + Cumulative Funding
                    cum_funding = float(p.get('cumulative_realized_funding_payment') or 0)
                    cum_fees = float(p.get('cumulative_fee') or 0)
                    # In GRVT, negative fee/funding means the trader is GETTING paid (rebate).
                    # So we invert the sign for the TUI display.
                    realized = -(cum_funding + cum_fees)
                    
                    liq_px = float(p.get('est_liquidation_price') or 0)
                    
                    # Fetch Funding Rate (Lite API aware)
                    try:
                        f_data = await self.grvt.get_funding_rate(raw_inst)
                        if f_data:
                            # Rate is ratio (0.0001), Interval is hours (8)
                            rate = float(f_data.get('rate') or 0)
                            interval = int(f_data.get('interval') or 8)
                            # Formula: Rate * (24 / Interval) * 365 * 100%
                            apy = rate * (24 / interval) * 365 * 100
                            apy_str = f"{apy:+.2f}%"
                        else:
                            apy_str = "--"
                    except Exception as fe:
                        self.log_msg(f"Funding Calc Error {asset}: {fe}")
                        apy_str = "??"

                    pid = f"grvt_{asset}"
                    current_ids.add(pid)
                    
                    # Ensure this instrument is being polled
                    if raw_inst not in self.grvt.stream_manager.active_instruments:
                        new_list = self.grvt.stream_manager.active_instruments + [raw_inst]
                        self.grvt.stream_manager.update_instruments(new_list)
                    
                    new_positions_data.append({
                        "id": pid, "asset": asset, "side": side, "size": size, 
                        "entry": entry, "dex": "GRVT", "mark": mark, "pnl": pnl,
                        "realized": realized,
                        "apy": apy if 'apy' in locals() else 0,
                        "liq_px": liq_px
                    })

                    # Delta Calc
                    delta = size if side == "LONG" else -size
                    
                    total_upl += pnl
                    total_delta += delta

                    # Color PnL
                    color = "green" if pnl >= 0 else "red"
                    pnl_str = f"[{color}]${pnl:+.2f}[/]"
                    
                    # Color Fees/Fund
                    f_color = "green" if realized >= 0 else "red"
                    fees_str = f"[{f_color}]${realized:+.2f}[/]"
                    
                    net_pnl = pnl + realized
                    n_color = "green" if net_pnl >= 0 else "red"
                    net_pnl_str = f"[{n_color}]${net_pnl:+.2f}[/]"
                    
                    liq_str = f"${liq_px:,.2f}" if liq_px > 0 else "--"

                    # Update Table
                    if pid in table.rows:
                        # Update existing
                        table.update_cell(pid, "Side", side)
                        table.update_cell(pid, "Size", f"{size:.4f}")
                        table.update_cell(pid, "Entry", f"${entry:,.2f}")
                        table.update_cell(pid, "Mark", f"${mark:,.2f}")
                        table.update_cell(pid, "PnL", pnl_str)
                        table.update_cell(pid, "Fees", fees_str)
                        table.update_cell(pid, "Net PnL", net_pnl_str)
                        table.update_cell(pid, "Liq Px", liq_str)
                        table.update_cell(pid, "Funding", apy_str)
                    else:
                        # Add new
                        table.add_row(
                            f"GRVT-{asset}", side, f"{size:.4f}", f"${entry:,.2f}", 
                            f"${mark:,.2f}", pnl_str, fees_str, net_pnl_str, apy_str, "--", liq_str, key=pid
                        )
                except Exception as loop_err:
                     self.log_msg(f"GRVT Loop Error: {loop_err}")


            # --- PROCESS EXTENDED ---
            for p in e_pos:
                try:
                    mkt = p.get('market', 'ETH-USD')
                    asset = mkt.split('-')[0]
                    raw_size = float(p.get('size') or 0)
                    if raw_size == 0: continue
                    
                    side_raw = str(p.get('side', 'BUY')).upper()
                    # Standardize side mapping
                    side = "LONG" if (side_raw == "BUY" or side_raw == "LONG") else "SHORT"
                    size = abs(raw_size)
                    
                    entry = float(p.get('open_price') or 0)
                    # Position endpoint mark price might be stale. Fetch live ticker.
                    try:
                        ticker = await self.ext.get_ticker(mkt)
                        mark = float(ticker.get("last_price") or 0)
                        if mark == 0: mark = float(p.get('mark_price') or 0)
                        
                        # Fetch Funding
                        fr = await self.ext.get_funding_rate(mkt)
                        apy = float(fr or 0) * 24 * 365 * 100
                        apy_str = f"{apy:.2f}%"
                    except:
                        mark = float(p.get('mark_price') or 0)
                        apy_str = "??"

                    pnl = float(p.get('unrealised_pnl') or 0)
                    realized = float(p.get('realised_pnl') or 0)
                    liq_px = float(p.get('liquidation_price') or 0)
                    
                    pid = f"ext_{asset}"
                    current_ids.add(pid)

                    new_positions_data.append({
                        "id": pid, "asset": asset, "side": side, "size": size, 
                        "entry": entry, "dex": "EXT", "mark": mark, "pnl": pnl,
                        "realized": realized,
                        "apy": apy if 'apy' in locals() else 0,
                        "liq_px": liq_px
                    })
                    
                    delta = size if side == "LONG" else -size
                    
                    total_upl += pnl
                    total_delta += delta

                    color = "green" if pnl >= 0 else "red"
                    pnl_str = f"[{color}]${pnl:+.2f}[/]"
                    
                    f_color = "green" if realized >= 0 else "red"
                    fees_str = f"[{f_color}]${realized:+.2f}[/]"
                    
                    net_pnl = pnl + realized
                    n_color = "green" if net_pnl >= 0 else "red"
                    net_pnl_str = f"[{n_color}]${net_pnl:+.2f}[/]"
                    
                    liq_str = f"${liq_px:,.2f}" if liq_px > 0 else "--"

                    if pid in table.rows:
                        table.update_cell(pid, "Side", side)
                        table.update_cell(pid, "Size", f"{size:.4f}")
                        table.update_cell(pid, "Entry", f"${entry:,.2f}")
                        table.update_cell(pid, "Mark", f"${mark:,.2f}")
                        table.update_cell(pid, "PnL", pnl_str)
                        table.update_cell(pid, "Fees", fees_str)
                        table.update_cell(pid, "Net PnL", net_pnl_str)
                        table.update_cell(pid, "Liq Px", liq_str)
                        table.update_cell(pid, "Funding", apy_str)
                    else:
                        table.add_row(
                            f"EXT-{asset}", side, f"{size:.4f}", f"${entry:,.2f}", 
                            f"${mark:,.2f}", pnl_str, fees_str, net_pnl_str, apy_str, "--", liq_str, key=pid
                        )
                except Exception as loop_err:
                    self.log_msg(f"EXT Loop Error: {loop_err}")


            # --- CALC NET APY FOR HEDGES ---
            try:
                # Group by Asset
                assets = {}
                for pos in new_positions_data:
                    a = pos['asset']
                    if a not in assets: assets[a] = {}
                    assets[a][pos['dex']] = pos
                
                self.log_msg(f"DEBUG: Active Assets found: {list(assets.keys())}")

                for asset, legs in assets.items():
                    self.log_msg(f"DEBUG: Processing {asset} | Legs: {list(legs.keys())}")
                    if "GRVT" in legs and "EXT" in legs:
                        try:
                            # We have a hedge!
                            g_apy_raw = legs["GRVT"].get("apy", 0)
                            e_apy_raw = legs["EXT"].get("apy", 0)
                            
                            g_side = legs["GRVT"].get("side")
                            e_side = legs["EXT"].get("side")
                            
                            # Funding Convention: Rate > 0 means Longs pay Shorts.
                            # Effective APY for each leg:
                            # - If LONG: Receiving if Rate < 0, paying if Rate > 0 -> APY = -Rate
                            # - If SHORT: Receiving if Rate > 0, paying if Rate < 0 -> APY = +Rate
                            eff_g = float(g_apy_raw) if g_side == "SHORT" else -float(g_apy_raw)
                            eff_e = float(e_apy_raw) if e_side == "SHORT" else -float(e_apy_raw)
                            
                            net_apy = eff_g + eff_e
                            
                            net_color = "green" if net_apy > 0 else "red"
                            net_str = f"[{net_color}]{net_apy:.2f}%[/{net_color}]"
                            
                            for pos in new_positions_data:
                                if pos['asset'] == asset:
                                     pos['net_apy'] = net_str
                            
                            table.update_cell(legs["GRVT"]["id"], "Net APY", net_str)
                            table.update_cell(legs["EXT"]["id"], "Net APY", net_str)
                            
                            # --- BREAKEVEN/EXIT HIGHLIGHTING ---
                            net_data = self.risk.optimizer.calculate_net_position_pnl(legs)
                            is_profitable = net_data.get("is_profitable", False)
                            net_profit = net_data.get("net_profit", 0.0)
                            
                            # Check age using consistent API history
                            is_old_enough = False
                            age_hrs = 0
                            
                            try:
                                # ALWAYS use API history. The local DB resets age on every auto-hedge/unwind
                                age_hrs = await self._fetch_position_age(asset)
                                self.log_msg(f"DEBUG: {asset} Age: {age_hrs:.1f}h")
                                # --- 24h MILESTONE ALERT ---
                                if age_hrs >= 24:
                                    m24_alert_key = f"24h_milestone_{asset}"
                                    if not hasattr(self, 'last_alerts'): self.last_alerts = {}
                                    last_m24 = self.last_alerts.get(m24_alert_key, 0)
                                    now_t = time.time()
                                    
                                    self.log_msg(f"DEBUG: {asset} 24h Milestone check (last_sent={last_m24})")
                                    
                                    if (now_t - last_m24) > 86400: # 24h throttle
                                        self.last_alerts[m24_alert_key] = now_t
                                        await self.telegram.send_message(
                                            f"⏰ **TRADE MILESTONE**: {asset}\n"
                                            f"This trade has been 24 hours. Time to create 2 new ones, each should be $1075 in size"
                                        )
                                        self.log_msg(f"✅ Sent Telegram 24h Milestone Alert for {asset}")

                                if age_hrs > 48:
                                    is_old_enough = True

                            except Exception as e:
                                self.log_msg(f"Age Calc Error {asset}: {e}")
                            
                            if is_profitable and is_old_enough:
                                # Throttled Alert (once per day per asset)
                                alert_key = f"exit_alert_{asset}"
                                if not hasattr(self, 'last_alerts'): self.last_alerts = {}
                                last_a = self.last_alerts.get(alert_key, 0)
                                now_t = time.time()
                                if (now_t - last_a) > 86400:
                                    self.last_alerts[alert_key] = now_t
                                    await self.telegram.send_message(
                                        f"🚀 **EXIT OPPORTUNITY**: {asset}\n"
                                        f"Net Profit: ${net_profit:.2f} (After exit fees)\n"
                                        f"Age: {age_hrs:.1f}h\n"
                                        f"Action: Consider Smart Unwind."
                                    )
                                    self.log_msg(f"✅ Sent Telegram Exit Alert for {asset}")
                             
                            if is_profitable:
                                # Color the Net APY cell green if profitable
                                pass 
                            else:
                                pass
                                 
                        except Exception as e:
                            self.log_msg(f"Risk Logic Error {asset}: {e}")
                    else:
                        for pos in new_positions_data:
                            if pos['asset'] == asset:
                                 pos['net_apy'] = "--"
                        try:
                            if "GRVT" in legs: table.update_cell(legs["GRVT"]["id"], "Net APY", "--")
                            if "EXT" in legs: table.update_cell(legs["EXT"]["id"], "Net APY", "--")
                        except:
                            pass
            except Exception as e:
                with open("/tmp/dnaf_debug.log", "a") as f:
                    f.write(f"OUTER GROUPING ERROR: {e}\n")
                import traceback
                traceback.print_exc()

            # --- CLEANUP ---
            # Remove closed positions
            rows_to_remove = [k.value for k in table.rows.keys() if k.value not in current_ids]
            for r in rows_to_remove:
                table.remove_row(r)
                
            # Update State
            self.positions_data = new_positions_data
            
            # Update Metrics
            self.query_one("#metrics", MetricsWidget).upl = total_upl
            self.query_one("#metrics", MetricsWidget).delta = total_delta

        except Exception as e:
            err_str = str(e)
            if "503" in err_str or "504" in err_str:
                try:
                    self.query_one("#metrics", MetricsWidget).risk_status = "EXT_DELAY (503)"
                except: pass
                self.log_msg("⚠️ Extended API Delay (503/504). Retrying next cycle...")
            else:
                self.log_msg(f"🔥 FATAL UPDATE ERROR: {e}")
            
            with open("/tmp/dnaf_debug.log", "a") as f:
                f.write(f"CRASH: {datetime.now()} - {e}\n")
            import traceback
            traceback.print_exc()


    async def action_quit(self):
        """Clean shutdown."""
        try:
            self.log_msg("🛑 Shutting down...")
            self.is_paused = True
            
            # Close Clients with 2s safety timeout
            if hasattr(self, 'grvt'):
                try:
                    await asyncio.wait_for(self.grvt.close(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass

            if hasattr(self, 'ext'):
                try:
                    await asyncio.wait_for(self.ext.close(), timeout=2.0)
                except asyncio.TimeoutError:
                    pass
        finally:
            self.exit()

if __name__ == "__main__":
    app = DNAFTerminal()
    app.run()
