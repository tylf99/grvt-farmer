from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Header, Footer, DataTable, Label
from textual.containers import Container, Vertical
import asyncio

class MonitorScreen(Screen):
    BINDINGS = [
        ("escape", "app.pop_screen", "Back"),
        ("r", "refresh_data", "Refresh"),
        ("m", "app.pop_screen", "Back"),
    ]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Container(
            Label("Opportunity Monitor (Scanning...)", id="monitor_status"),
            DataTable(id="monitor_table"),
            id="monitor_container"
        )
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns(
            "Asset", 
            "GRVT APY", 
            "Ext APY", 
            "Net APY", 
            "Safe?"
        )
        # Trigger initial scan
        self.run_worker(self.action_refresh_data())

    async def action_refresh_data(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        label = self.query_one("#monitor_status", Label)
        label.update("Scanning Markets... (This may take a few seconds)")
        
        try:
            app = self.app
            if not hasattr(app, "grvt") or not hasattr(app, "ext"):
                label.update("Error: Clients not connected.")
                return

            # 1. Fetch Markets dynamically
            # GRVT Instruments
            try:
                grvt_insts = await app.grvt.get_instruments()
            except Exception as e:
                label.update(f"Failed to fetch GRVT instruments: {e}")
                return

            # Extended Markets
            try:
                # get_markets returns list of market objects
                ext_markets = await app.ext.get_markets()
            except Exception as e:
                label.update(f"Failed to fetch Extended markets: {e}")
                return

            # 2. Parse & Intersect (Using Verified Logic)
            g_map = {}
            for i in grvt_insts:
                if not isinstance(i, str):
                    i = getattr(i, 'instrument_name', str(i))
                base = i.split('_')[0].upper()
                g_map[base] = i
            
            e_map = {}
            for m in ext_markets:
                name = getattr(m, 'name', None) or getattr(m, 'market_name', None)
                if not name and isinstance(m, dict):
                    name = m.get('name') or m.get('market_name')
                
                if name:
                    # Robust base extraction: BTC-USD, BTC_USDT, BTC/USD -> BTC
                    base = name.replace('_', '-').replace('/', '-').split('-')[0].upper()
                    e_map[base] = name

            # Intersection
            common_bases = sorted(list(set(g_map.keys()) & set(e_map.keys())))
            
            if not common_bases:
                label.update(f"No common assets! (GRVT:{len(g_map)}, EXT:{len(e_map)}) Check Logs.")
                app.log_msg(f"Monitor: No match. G-bases: {list(g_map.keys())[:5]} E-bases: {list(e_map.keys())[:5]}")
                return

            label.update(f"Found {len(common_bases)} pairs. Fetching funding rates...")
            
            rows = []
            skipped_count = 0
            
            for base in common_bases:
                g_sym = g_map[base]
                e_sym = e_map[base]
                
                # Fetch Rates
                try:
                    # Short timeout for monitor loop to prevent hanging
                    g_rate = await asyncio.wait_for(app.grvt.get_funding_rate(g_sym), timeout=3.0)
                    e_rate = await asyncio.wait_for(app.ext.get_funding_rate(e_sym), timeout=3.0)
                    
                    if g_rate is None or e_rate is None:
                        raise ValueError("Funding rate unavailable (None)")
                    
                    # --- NEW: Inactivity Filtering ---
                    # Also fetch tickers to check for 0 price/depth
                    g_ticker = await app.grvt.get_ticker(g_sym)
                    e_ticker = await app.ext.get_ticker(e_sym)
                    
                    # Filter out markets with no price or no liquidity (zombie markets)
                    g_price = float(g_ticker.get('last_price', 0))
                    e_price = float(e_ticker.get('last_price', 0))
                    
                    if g_price <= 0 or e_price <= 0:
                        skipped_count += 1
                        continue
                        
                except Exception as e:
                    skipped_count += 1
                    app.log_msg(f"⚠️ Skip {base}: {str(e)}")
                    continue
                    
                # Calc APY (g_rate is now dict: {'rate': float, 'interval': int})
                # rate is a decimal ratio (0.0001 = 0.01%)
                g_val = float(g_rate['rate'])
                g_interval = int(g_rate.get('interval', 8)) 
                
                # Formula: Rate * (24 / Interval) * 365 * 100
                g_apy = g_val * (24 / g_interval) * 365 * 100
                
                # Extended Rate (Hyperliquid/Coinglass usually decimal or percent?)
                e_apy = float(e_rate) * 24 * 365 * 100
                
                # Net APY = Potential yield from collection arb (Absolute value)
                net_apy = abs(g_apy - e_apy)
                
                # app.log_msg(f"📊 {base} | G_Raw:{g_val} ({g_apy:.2f}%) | E_Raw:{e_rate} ({e_apy:.2f}%) | Net:{net_apy:.2f}%")
                
                is_safe = "✅" if net_apy > 0 else "⚠️" 
                net_color = "green"
                
                rows.append({
                    "data": (
                        base,
                        f"{g_apy:.2f}%",
                        f"{e_apy:.2f}%",
                        f"[{net_color}]{net_apy:.2f}%[/{net_color}]",
                        is_safe
                    ),
                    "net_apy": net_apy
                })

            # Update Table
            # Sort by raw net_apy
            rows.sort(key=lambda x: x["net_apy"], reverse=True)
            for r in rows:
                table.add_row(*r["data"])
                
            if not rows and common_bases:
                label.update(f"Oops! Found {len(common_bases)} pairs but all failed to load rates. Check Logs.")
            else:
                final_msg = f"Ready. {len(rows)} opportunities shown."
                if skipped_count > 0: final_msg += f" ({skipped_count} skipped)"
                label.update(final_msg)
            
        except Exception as e:
            label.update(f"Scan Failed: {str(e)}")
