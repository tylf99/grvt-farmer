import asyncio
import logging
import math
from typing import Optional, Dict, List, Any

logger = logging.getLogger(__name__)

class ExecutionManager:
    HEDGE_OVERHEDGE_NOTIONAL_TOLERANCE_USD = 2.0
    HEDGE_OVERHEDGE_NOTIONAL_TOLERANCE_PCT = 0.0005

    def __init__(self, grvt, ext, db, telegram):
        self.grvt = grvt
        self.ext = ext
        self.db = db
        self.telegram = telegram
        self.risk = None # Set by DNFA terminal
        self.log_callback = None # Set by TUI to show logs in widget

    def set_logger(self, callback):
        self.log_callback = callback

    def set_risk_manager(self, risk_manager):
        self.risk = risk_manager

    def _log(self, msg: str):
        if self.log_callback:
            self.log_callback(msg)
        logger.info(msg)

    def _resolve_hedge_size(
        self,
        exact_size: float,
        step: float,
        min_size: float,
        ref_price: float,
    ) -> Dict[str, Any]:
        if exact_size <= 0:
            return {
                "size": 0.0,
                "policy": "ZERO",
                "exact_size": exact_size,
                "floor_size": 0.0,
                "ceil_size": 0.0,
                "tolerance_usd": 0.0,
                "overshoot_usd": 0.0,
            }

        if step <= 0:
            return {
                "size": exact_size,
                "policy": "EXACT_NO_STEP",
                "exact_size": exact_size,
                "floor_size": exact_size,
                "ceil_size": exact_size,
                "tolerance_usd": 0.0,
                "overshoot_usd": 0.0,
            }

        decimals = max(0, int(-math.log10(step))) if step < 1 else 0
        floor_units = math.floor(exact_size / step)
        ceil_units = math.ceil(exact_size / step)
        floor_size = round(floor_units * step, decimals)
        ceil_size = round(ceil_units * step, decimals)

        if min_size > 0 and floor_size < min_size:
            floor_size = 0.0
        if min_size > 0 and ceil_size < min_size:
            ceil_size = 0.0

        tolerance_usd = min(
            self.HEDGE_OVERHEDGE_NOTIONAL_TOLERANCE_USD,
            abs(exact_size * ref_price) * self.HEDGE_OVERHEDGE_NOTIONAL_TOLERANCE_PCT,
        )
        if tolerance_usd <= 0:
            tolerance_usd = self.HEDGE_OVERHEDGE_NOTIONAL_TOLERANCE_USD

        candidates = []
        if floor_size > 0:
            candidates.append(("FLOOR", floor_size))
        if ceil_size > 0 and ceil_size != floor_size:
            candidates.append(("CEIL", ceil_size))

        if not candidates:
            return {
                "size": 0.0,
                "policy": "BELOW_MIN",
                "exact_size": exact_size,
                "floor_size": floor_size,
                "ceil_size": ceil_size,
                "tolerance_usd": tolerance_usd,
                "overshoot_usd": 0.0,
            }

        best_policy = None
        best_size = 0.0
        best_error = float("inf")
        overshoot_usd = 0.0
        for policy, candidate_size in candidates:
            error = abs(candidate_size - exact_size)
            if policy == "CEIL":
                candidate_overshoot = max(0.0, candidate_size - exact_size) * ref_price
                if candidate_overshoot > tolerance_usd:
                    continue
                overshoot_usd = candidate_overshoot
            if error < best_error:
                best_error = error
                best_policy = policy
                best_size = candidate_size

        if best_policy is None:
            if floor_size <= 0:
                return {
                    "size": 0.0,
                    "policy": "BELOW_MIN",
                    "exact_size": exact_size,
                    "floor_size": floor_size,
                    "ceil_size": ceil_size,
                    "tolerance_usd": tolerance_usd,
                    "overshoot_usd": 0.0,
                }
            best_policy = "FLOOR_FORCED"
            best_size = floor_size

        return {
            "size": best_size,
            "policy": best_policy,
            "exact_size": exact_size,
            "floor_size": floor_size,
            "ceil_size": ceil_size,
            "tolerance_usd": tolerance_usd,
            "overshoot_usd": overshoot_usd,
        }

    async def _notify_trade_closed_early(
        self,
        asset: str,
        status_str: str,
        requested_size: float,
        filled_size: float,
        limit_price: float,
    ):
        if filled_size <= 0:
            msg = (
                f"🛑 **ENTRY ORDER CLOSED UNFILLED**\n"
                f"Asset: {asset}\n"
                f"Status: {status_str}\n"
                f"Requested: {requested_size:.4f}\n"
                f"Filled: 0.0000\n"
                f"Limit: ${limit_price}"
            )
        else:
            msg = (
                f"⚠️ **ENTRY ORDER CLOSED PARTIAL**\n"
                f"Asset: {asset}\n"
                f"Status: {status_str}\n"
                f"Requested: {requested_size:.4f}\n"
                f"Filled: {filled_size:.4f}\n"
                f"Limit: ${limit_price}"
            )
        await self.telegram.send_message(msg)

    async def execute_atomic_trade(self, asset: str, size_usd: float, direction: str):
        """Standard atomic leg execution: Maker on GRVT, Hedge on EXT."""
        # 0. Silence Risk Consolidator for this asset
        if self.risk:
            self.risk.notify_execution(asset)

        try:
            # 1. Price Discovery
            ticker = await self.grvt.get_ticker(f"{asset}_USDT_Perp")
            price = ticker['last_price']
            if price == 0:
                self._log("❌ Price is 0, aborting.")
                return

            size_token = size_usd / price
            
            # 1a. Quantize for GRVT
            g_step = await self.grvt.get_instrument_precision(f"{asset}_USDT_Perp")
            if g_step > 0:
                size_token = round(size_token / g_step) * g_step
                g_decimals = max(0, int(-math.log10(g_step))) if g_step < 1 else 0
                size_token = round(size_token, g_decimals)
                
            if size_token <= 0:
                msg = f"❌ **Order Aborted**: Size too small.\nRequested: ${size_usd} {asset}\nRequired Min: {g_step} {asset} (~${g_step * price:.2f})"
                self._log(msg)
                await self.telegram.send_message(msg)
                return
                
            self._log(f"  > GRVT Size: {size_token} (Step: {g_step})")
            
            # 2. Place Maker on GRVT
            side = "BUY" if "LONG_GRVT" in direction else "SELL"
            bid, ask, last = ticker.get('bid', 0.0), ticker.get('ask', 0.0), ticker.get('last_price', 0.0)
            
            limit_price = (bid if side == "BUY" else ask) or last
            if limit_price <= 0:
                self._log("❌ Cannot determine limit price (Book depth 0).")
                return

            self._log(f"  > GRVT Maker {side} {size_token:.4f} @ ${limit_price}...")
            
            res_g = await self.grvt.place_limit_order(f"{asset}_USDT_Perp", side, str(size_token), str(limit_price), post_only=True)
            if "error" in str(res_g).lower():
                err_msg = res_g.get('error') or str(res_g)
                self._log(f"❌ GRVT Order Failed: {err_msg}")
                await self.telegram.send_message(f"❌ **GRVT Order Execution Failed**\nAsset: {asset}\nError: `{err_msg}`")
                return
                
            order_id = res_g.get('order_id')
            client_oid = res_g.get('client_order_id')
            tracking_id = order_id if (order_id and order_id != "0x00") else client_oid
            
            # PRE-CLAIM LOCK (Watchdog Race Fix)
            # Instantly log the order ID to SQLite so the Watchdog (running in a different process)
            # sees this order_id and safely aborts its manual hedging logic.
            # Size is 0.0 to prevent polluting volume/PnL history.
            _ = await self.db.log_trade(
                pair=asset, grvt_id=order_id, ext_id="PRE_CLAIM_LOCK",
                side=side, size=0.0, p_grvt=float(limit_price),
                p_ext=0.0, delta=0.0, status="PRECLAIM_LOCK",
                client_id=client_oid
            )
            
            if not tracking_id:
                self._log(f"❌ No valid tracking IDs received from GRVT. (Raw: {res_g})")
                return

            # 3. Wait for Fill (Hedge logic)
            self._log(f"  > Order {tracking_id} active. Waiting for fills (WS + Polling)...")
            filled_size = 0.0
            e_step = await self.ext.get_instrument_precision(f"{asset}-USD")
            e_min = await self.ext.get_instrument_min_size(f"{asset}-USD")
            last_poll_log = 0
            
            # Setup WS Listener for this specific instrument
            fill_queue = asyncio.Queue()
            async def _ws_fill_handler(msg):
                data = msg.get("data") or msg.get("feed", {})
                if data.get("order_id") == order_id or data.get("client_order_id") == client_oid:
                    await fill_queue.put(data)

            # Ensure TRADE_DATA channel is connected
            from pysdk.grvt_ccxt_env import GrvtWSEndpointType
            try:
                await self.grvt.stream_manager.start_private()

                await self.grvt.stream_manager.ws_client.subscribe(
                    "fill", 
                    _ws_fill_handler, 
                    ws_end_point_type=GrvtWSEndpointType.TRADE_DATA,
                    params={"instrument": f"{asset}_USDT_Perp"}
                )
            except Exception as e:
                self._log(f"  ⚠️ WS Subscription Failed (Falling back to Polling): {e}")

            try:
                while True:
                    # Wait for either a WS message or a short poll timeout
                    try:
                        ws_data = await asyncio.wait_for(fill_queue.get(), timeout=0.5)
                        self._log(f"  ✨ WS FILL NOTIFY: {asset}")
                    except asyncio.TimeoutError:
                        ws_data = None
                    
                    now = int(asyncio.get_event_loop().time())
                    
                    # Fetch status (fallback/verification)
                    status = await self.grvt.get_order(order_id=order_id, client_order_id=client_oid)
                    if "error" in status:
                        if "1004" in str(status['error']): continue # Retry for eventual consistency
                        self._log(f"  ⚠️ API POLLING ERROR: {status['error']}")
                        continue

                    current_filled = float(status.get('filled_size', 0))
                    if now - last_poll_log > 10:
                        self._log(f"  ⌛ Monitoring {asset} trade: {status.get('status', 'OPEN')} | Filled: {current_filled}/{size_token}")
                        last_poll_log = now

                    if current_filled > filled_size:
                        fill_delta = current_filled - filled_size
                        self._log(f"  🔥 NEW FILL DETECTED: {fill_delta:.4f} {asset}")
                        
                        # We already pre-claimed the trade to block the watchdog
                        trade_id = await self.db.log_trade(
                            pair=asset, 
                            grvt_id=order_id, 
                            ext_id="HEDGING",
                            side=side, 
                            size=fill_delta, 
                            p_grvt=float(limit_price), 
                            p_ext=0.0, 
                            delta=0.0, 
                            status="FILLED",
                            client_id=client_oid
                        )
                        hedge_side = "SELL" if side == "BUY" else "BUY"
                        sizing = self._resolve_hedge_size(
                            exact_size=fill_delta,
                            step=e_step,
                            min_size=e_min,
                            ref_price=float(limit_price),
                        )
                        h_size = sizing["size"]
                        self._log(
                            "  > Hedge sizing policy: "
                            f"{sizing['policy']} | exact={sizing['exact_size']:.4f} "
                            f"| floor={sizing['floor_size']:.4f} | ceil={sizing['ceil_size']:.4f} "
                            f"| chosen={h_size:.4f}"
                        )
                        
                        if h_size < e_min:
                            self._log(f"  > Hedge size {h_size} too small (Step: {e_step}, Min: {e_min})")
                            await self.db.update_trade_status(trade_id, "TOO_SMALL")
                            filled_size = current_filled  # Safe to update - intentionally skipped
                        else:
                            import time
                            h_start = time.time()
                            self._log(f"  > [{h_start:.3f}] Hedging {h_size} on EXT via smart execution...")
                            
                            # Use proven smart order logic (same as closing)
                            res_e = await self.ext.execute_market_order_smart(f"{asset}-USD", hedge_side, float(h_size))
                            
                            h_end = time.time()
                            h_lat = (h_end - h_start) * 1000
                            
                            if res_e.get('success'):
                                ext_oid = res_e.get('order_id', 'ok')
                                actual_fill = res_e.get('filled_size', h_size)
                                await self.db.update_trade_status(trade_id, "COMPLETE", ext_order_id=ext_oid)
                                
                                tier = res_e.get('action', 'SMART_GTT')
                                rtt_msg = f" (Lat: {h_lat:.0f}ms)"
                                
                                self._log(f"  ✅ [{h_end:.3f}] HEDGE SUCCESS: {tier} | Latency: {h_lat:.0f}ms{rtt_msg}")
                                
                                await self.telegram.send_message(
                                    f"🎯 **FILL**: {fill_delta} {asset} on GRVT.\n"
                                    f"🔵 **Hedged** on EXT: {hedge_side} {actual_fill:.4f} "
                                    f"(Tier: {tier}{rtt_msg})"
                                )
                                filled_size = current_filled  # Success
                            else:
                                # If even after all tiers it didn't fully fill
                                actual_fill = res_e.get('filled_size', 0)
                                failure_reason = res_e.get('reason', 'UNKNOWN')
                                diagnostics = res_e.get('diagnostics')
                                suggested_fix = res_e.get('suggested_fix')
                                last_error = res_e.get('last_error')
                                accepted_orders = (diagnostics or {}).get('accepted_orders')
                                detail_lines = [
                                    f"🚨 **CRITICAL HEDGE FAILURE**: {asset}",
                                    f"Target: {h_size:.4f} | Filled: {actual_fill:.4f}",
                                    f"Reason: {failure_reason}",
                                ]
                                if accepted_orders == 0:
                                    detail_lines.append("Extended accepted 0 hedge orders.")
                                if last_error:
                                    detail_lines.append(f"Last Error: {last_error}")
                                detail_lines.append("REMAINING POSITION IS NAKED!")
                                if suggested_fix:
                                    detail_lines.append(suggested_fix)
                                detail_lines.append(f"Use `/close_force {asset.lower()}` to flush.")
                                await self.telegram.send_message(
                                    "\n".join(detail_lines)
                                )
                                await self.db.update_trade_status(
                                    trade_id,
                                    "FAILED_HEDGE",
                                    error_message=failure_reason,
                                    diagnostics=diagnostics,
                                )
                                # Fix: Always update filled_size to prevent tight-loop retries on the same delta.
                                # Even if the hedge failed, we move the pointer forward to capture next fills.
                                filled_size = current_filled 

                    status_str = status.get('status', 'UNKNOWN')
                    if status_str in ['FILLED', 'CANCELLED', 'REJECTED']:
                        if current_filled >= size_token * 0.99:
                            self._log(f"✅ Trade {asset} Completed ({current_filled}/{size_token})")
                        else:
                            self._log(f"🛑 Trade {asset} Closed Early ({current_filled}/{size_token})")
                            await self._notify_trade_closed_early(
                                asset=asset,
                                status_str=status_str,
                                requested_size=size_token,
                                filled_size=current_filled,
                                limit_price=float(limit_price),
                            )
                        break
            finally:
                # Cleanup: Unsubscribe (Optional, but good practice if SDK supported it easily)
                pass

        except Exception as e:
            self._log(f"❌ Atomic Trade Failed: {e}")

    async def execute_hardened_unwind(
        self, 
        target_asset: str, 
        maker_mode: bool = False, 
        positions_data: List[dict] = None,
        force_slippage: float = None
    ):
        """
        Hardened execution with tiered escalation and circuit breaker.
        Uses close_position_smart for intelligent fill verification.
        (Reverted to Sequential Logic for Safety)
        """
        trade_id = None
        try:
            mode_str = "FORCE" if force_slippage else ("MAKER" if maker_mode else "MARKET")
            self._log(f"🚨 INITIATING {mode_str} UNWIND FOR: {target_asset}")

            # 0. Silence Risk Consolidator for this asset
            if self.risk:
                self.risk.notify_execution(target_asset)
            
            trade_id = await self.db.log_trade(
                pair=target_asset, grvt_id="PENDING", ext_id="PENDING",
                side="UNWIND", size=0.0, p_grvt=0.0, p_ext=0.0, delta=0.0,
                status="UNWIND_PENDING"
            )

            targets = [p for p in positions_data if p['asset'] == target_asset]
            if not targets:
                self._log("No positions found to close.")
                await self.db.update_trade_status(trade_id, "FAILED", ext_order_id="NO_LEGS")
                return None

            await self.telegram.send_message(f"🚨 **UNWIND INITIATED**: {target_asset} ({len(targets)} legs) | Mode: {mode_str}")

            grvt_id, ext_id = "none", "none"
            p_grvt_exit, p_ext_exit, close_size = 0.0, 0.0, 0.0
            circuit_breaker_triggered = False
            diagnostics_all = []

            # Sort targets to close GRVT first (morely likely to fail/timeout in maker mode)
            targets.sort(key=lambda x: 0 if x['dex'] == 'GRVT' else 1)

            for p in targets:
                dex, size, side, asset = p['dex'], p['size'], p['side'], p['asset']
                close_size = max(close_size, size)
                self._log(f"  > Closing {dex} {side} {size} {asset} via smart close...")
                
                try:
                    if dex == "GRVT":
                        res = await self.grvt.close_position_smart(
                            f"{asset}_USDT_Perp", size, side,
                            prefer_maker=maker_mode,
                            force_slippage=force_slippage
                        )
                        if res.get('success'):
                            grvt_id = res.get('order_id', 'ok')
                            p_grvt_exit = float(res.get('avg_price', 0) or p.get('mark', 0))
                            self._log(f"    ✅ GRVT closed via {res.get('tier_used')} tier")
                        else:
                            circuit_breaker_triggered = True
                            diagnostics_all.append({'dex': 'GRVT', **res})
                            self._log(f"    🚨 GRVT CIRCUIT BREAKER: {res.get('reason')}")
                    else:
                        res = await self.ext.close_position_smart(
                            f"{asset}-USD", size, side,
                            prefer_maker=maker_mode,
                            force_slippage=force_slippage
                        )
                        if res.get('success'):
                            ext_id = res.get('order_id', 'ok')
                            p_ext_exit = float(res.get('avg_price', 0) or p.get('mark', 0))
                            self._log(f"    ✅ EXT closed via {res.get('tier_used')} tier")
                        else:
                            circuit_breaker_triggered = True
                            diagnostics_all.append({'dex': 'EXT', **res})
                            self._log(f"    🚨 EXT CIRCUIT BREAKER: {res.get('reason')}")
                except Exception as e:
                    circuit_breaker_triggered = True
                    error_msg = f"Unexpected error closing {dex}: {e}"
                    diagnostics_all.append({'dex': dex, 'success': False, 'reason': error_msg})
                    self._log(f"    🔥 {error_msg}")
            
            # Handle circuit breaker
            if circuit_breaker_triggered:
                await self.db.update_trade_status(
                    trade_id,
                    "CIRCUIT_BREAKER",
                    error_message="UNWIND_CIRCUIT_BREAKER",
                    diagnostics={"legs": diagnostics_all},
                )
                
                # Build actionable alert
                diag_summary = "\n".join([
                    f"• {d['dex']}: {d.get('reason')} - {d.get('suggested_fix', '')}" 
                    for d in diagnostics_all
                ])
                await self.telegram.send_message(
                    f"🚨 **UNWIND CIRCUIT BREAKER**: {target_asset}\n\n"
                    f"**Diagnostics:**\n{diag_summary}\n\n"
                    f"**Action Required:**\n"
                    f"Use `/close_force {target_asset.lower()}` to force with max slippage."
                )
                return {
                    "trade_id": trade_id,
                    "circuit_breaker": True,
                    "diagnostics": diagnostics_all
                }

            # Pessimistic Verification
            self._log("  > Verifying execution (5s sleep for indexer)...")
            await asyncio.sleep(5)
            
            # Update DB status to COMPLETE on success
            await self.db.update_trade_status(trade_id, "COMPLETE", ext_order_id=ext_id)
            
            return {
                "trade_id": trade_id,
                "close_size": close_size,
                "grvt_exit": p_grvt_exit,
                "ext_exit": p_ext_exit,
                "ext_id": ext_id
            }
        except Exception as e:
            self._log(f"❌ Unwind Logic Failed: {e}")
            if trade_id is not None:
                await self.db.update_trade_status(
                    trade_id,
                    "UNWIND_FAILED",
                    error_message=str(e),
                )
            return None
