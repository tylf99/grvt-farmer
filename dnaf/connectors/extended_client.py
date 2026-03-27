import httpx
import logging
import asyncio
import json
import time
from typing import List, Dict, Any, Optional
from decimal import Decimal
import aiohttp
from fast_stark_crypto import get_public_key
from x10.perpetual.trading_client.trading_client import PerpetualTradingClient
from x10.perpetual.accounts import StarkPerpetualAccount
from x10.perpetual.configuration import TESTNET_CONFIG, MAINNET_CONFIG
from x10.perpetual.orders import OrderSide, TimeInForce
from dnaf.auth.extended import ExtendedAuth

logger = logging.getLogger(__name__)

class ExtendedClient:
    def __init__(self, auth: ExtendedAuth):
        self.auth = auth
        self.base_url = auth.base_url
        
        # Derive Public Key from Stark Key
        if isinstance(auth.stark_key, str):
            stark_int = int(auth.stark_key, 16)
        else:
            stark_int = auth.stark_key
        pub_key_int = get_public_key(stark_int)
        pub_key_hex = hex(pub_key_int)
        
        # Initialize SDK Account
        self.account = StarkPerpetualAccount(
            vault=auth.vault_id or 0,
            private_key=auth.stark_key,
            public_key=pub_key_hex,
            api_key=auth.api_key
        )
        
        # Initialize SDK Trading Client
        config = TESTNET_CONFIG if auth.env == "testnet" else MAINNET_CONFIG
        
        # SDK 0.0.17+ has correct Starknet domains. 
        # We only override if strictly necessary for local debugging or specific version patches.
        self.sdk_client = PerpetualTradingClient(config, self.account)
        
        self.markets_dict: Dict[str, Any] = {}
        self.markets_cache_time: float = 0
        self.market_refresh_times: Dict[str, float] = {}
        self.MARKETS_CACHE_TTL: int = 60 # 60 seconds
        self.EXECUTION_MARKET_FRESHNESS_TTL: float = 0.5
        self._market_refresh_lock = asyncio.Lock()
        self._market_refresh_task: Optional[asyncio.Task] = None

    def get_account_stream_url(self) -> str:
        if self.auth.env == "testnet":
            return "wss://starknet.sepolia.extended.exchange/stream.extended.exchange/v1/account"
        return "wss://api.starknet.extended.exchange/stream.extended.exchange/v1/account"

    async def stream_account_updates(self, handler):
        """
        Subscribe to Extended private account updates and forward each decoded
        websocket payload to the provided async handler.
        """
        headers = self.auth.get_auth_headers()
        timeout = aiohttp.ClientTimeout(total=None, connect=10, sock_read=45)

        async with aiohttp.ClientSession(headers=headers, timeout=timeout) as session:
            async with session.ws_connect(
                self.get_account_stream_url(),
                heartbeat=15,
                autoping=True,
            ) as ws:
                logger.info("✅ Extended account websocket connected.")
                async for msg in ws:
                    if msg.type == aiohttp.WSMsgType.TEXT:
                        payload = json.loads(msg.data)
                        await handler(payload)
                    elif msg.type == aiohttp.WSMsgType.ERROR:
                        raise RuntimeError(f"Extended account websocket error: {ws.exception()}")
                    elif msg.type in (aiohttp.WSMsgType.CLOSE, aiohttp.WSMsgType.CLOSED):
                        break

    def _summarize_smart_order_failure(
        self,
        market_name: str,
        accepted_orders: int,
        total_filled: Decimal,
        remaining_size: Decimal,
        diagnostics: Dict[str, Any],
    ) -> Dict[str, Any]:
        last_error = next(
            (attempt.get("error") for attempt in reversed(diagnostics["attempts"]) if attempt.get("error")),
            None,
        )

        if accepted_orders == 0:
            return {
                "reason": "ORDER_NOT_ACCEPTED",
                "action": "CHECK_EXTENDED_API",
                "suggested_fix": (
                    f"Extended rejected every hedge attempt for {market_name} before any order was accepted. "
                    "Check exchange health, account permissions, and margin."
                ),
                "final_state": "ORDER_NOT_ACCEPTED",
                "last_error": last_error,
            }

        if total_filled <= Decimal("0"):
            return {
                "reason": "ZERO_FILL_ALL_TIERS",
                "action": "HUMAN_REQUIRED",
                "suggested_fix": (
                    f"Extended accepted hedge orders for {market_name} but none filled before cancel/expiry. "
                    "Use /close_force if exposure remains."
                ),
                "final_state": "ZERO_FILL",
                "last_error": last_error,
            }

        if remaining_size > Decimal("0"):
            return {
                "reason": "PARTIAL_FILL_ALL_TIERS",
                "action": "HUMAN_REQUIRED",
                "suggested_fix": (
                    f"Extended partially hedged {market_name} but left a remainder. "
                    "Use /close_force if exposure remains."
                ),
                "final_state": "PARTIAL_FILL",
                "last_error": last_error,
            }

        return {
            "reason": "COMPLETE",
            "action": "NONE",
            "suggested_fix": "",
            "final_state": "COMPLETE",
            "last_error": last_error,
        }

    async def _reconcile_terminal_fill(
        self,
        order_id: str,
        expected_size: Decimal,
        initial_filled: Decimal,
        attempts: int = 5,
        delay: float = 0.15,
    ) -> Decimal:
        """
        Extended's indexer sometimes reports FILLED before the filled amount field catches up.
        Give it a short window to reconcile. If it still claims FILLED with 0 filled,
        infer the requested size to avoid false partial/empty interpretation upstream.
        """
        if initial_filled > Decimal("0"):
            return initial_filled

        reconciled = initial_filled
        for _ in range(attempts):
            await asyncio.sleep(delay)
            try:
                status_resp = await self.sdk_client.account.get_order_by_id(order_id)
                if status_resp and status_resp.data:
                    reconciled = Decimal(str(getattr(status_resp.data, 'filled_amount_of_synthetic', 0)))
                    if reconciled > Decimal("0"):
                        logger.info(
                            f"Extended order {order_id}: reconciled filled amount to {reconciled}/{expected_size}"
                        )
                        return reconciled
            except Exception as reconcile_err:
                logger.warning(f"Fill reconciliation poll error for {order_id}: {reconcile_err}")

        logger.warning(
            f"Extended order {order_id}: terminal FILLED persisted with 0 reported fill. "
            f"Inferring requested size {expected_size}."
        )
        return expected_size

    async def _ensure_markets(self):
        """
        Ensures market data and correct Vault ID are loaded.
        """
        if not self.markets_dict:
            # 1. First, verify we have the correct Vault ID (StarkEx signature requirement)
            try:
                # Use get_balance to discover the real vault ID (very reliable in this SDK version)
                bal_resp = await self.sdk_client.account.get_balance()
                if bal_resp and hasattr(bal_resp.data, 'l2_vault_id'):
                    remote_vault = bal_resp.data.l2_vault_id
                    if str(remote_vault) != str(self.auth.vault_id):
                        logger.warning(f"⚠️ Vault Mismatch! .env: {self.auth.vault_id} vs Exchange: {remote_vault}. Auto-correcting...")
                        
                        # Update auth and re-init everything
                        self.auth.vault_id = str(remote_vault)
                        self.account = StarkPerpetualAccount(
                            vault=int(remote_vault),
                            private_key=self.auth.stark_key,
                            public_key=hex(get_public_key(int(self.auth.stark_key, 16))),
                            api_key=self.auth.api_key
                        )
                        config = getattr(self.sdk_client, "_PerpetualTradingClient__config", None)
                        if config:
                            # Force domain again just in case
                            if self.auth.env == "testnet":
                                config.starknet_domain.chain_id = "SN_SEPOLIA"
                            else:
                                config.starknet_domain.chain_id = "SN_MAIN"
                            
                            self.sdk_client = PerpetualTradingClient(config, self.account)
                            logger.info(f"✅ Vault ID updated to {remote_vault}. Signature calculation is now corrected.")
            except Exception as e:
                logger.error(f"🛠 Vault Discovery Warning (Safe to ignore if signature works): {e}")

        # 2. Fetch markets
        now = time.time()
        if not self.markets_dict or (now - self.markets_cache_time > self.MARKETS_CACHE_TTL):
            refresh_task = await self._ensure_market_refresh_task()
            await refresh_task

    async def _refresh_markets_snapshot(self) -> Dict[str, Any]:
        resp = await self.sdk_client.markets_info.get_markets()
        if resp and resp.data:
            now = time.time()
            refreshed_markets = {m.name: m for m in resp.data}
            self.markets_dict.update(refreshed_markets)
            self.market_refresh_times.update({name: now for name in refreshed_markets})
            self.markets_cache_time = now
            logger.debug(
                f"🔄 Extended market snapshot refreshed ({len(refreshed_markets)} updates, {len(self.markets_dict)} cached)"
            )
        return self.markets_dict

    async def _ensure_market_refresh_task(self) -> asyncio.Task:
        task = self._market_refresh_task
        if task and not task.done():
            return task

        async with self._market_refresh_lock:
            task = self._market_refresh_task
            if task and not task.done():
                return task

            task = asyncio.create_task(self._refresh_markets_snapshot())
            self._market_refresh_task = task

            def _clear_refresh_task(done_task: asyncio.Task) -> None:
                if self._market_refresh_task is done_task:
                    self._market_refresh_task = None

            task.add_done_callback(_clear_refresh_task)
            return task

    async def _get_execution_market(
        self,
        market_name: str,
        freshness_ttl: Optional[float] = None,
    ) -> Optional[Any]:
        await self._ensure_markets()
        ttl = self.EXECUTION_MARKET_FRESHNESS_TTL if freshness_ttl is None else max(0.0, freshness_ttl)
        now = time.time()
        cached_market = self.markets_dict.get(market_name)
        market_refresh_time = self.market_refresh_times.get(market_name, 0.0)
        if cached_market and (now - market_refresh_time) <= ttl:
            logger.debug(f"Extended execution market cache hit for {market_name}")
            return cached_market

        refresh_task = await self._ensure_market_refresh_task()
        if cached_market is not None:
            logger.debug(f"Extended execution market stale-cache fallback for {market_name}")
            return cached_market

        logger.debug(f"Extended execution market awaiting refresh for {market_name}")
        refreshed = await refresh_task
        return refreshed.get(market_name)

    async def get_markets(self) -> List[Any]:
        """
        Fetches market information.
        """
        resp = await self.sdk_client.markets_info.get_markets()
        return resp.data if resp.data else []

    async def get_balances(self) -> Dict[str, Any]:
        """
        Fetches user balances and extracts equity.
        """
        resp = await self.sdk_client.account.get_balance()
        
        # CRITICAL: Raise on non-OK status to avoid false data
        if hasattr(resp, "status") and resp.status != "OK":
            error_msg = getattr(resp, "error", str(resp))
            raise RuntimeError(f"X10 Balance Fetch Failed: {error_msg}")

        data = resp.data
        if data:
            equity = getattr(data, "account_value", 0) or getattr(data, "equity", 0)
            return {
                "total_equity": float(equity),
                "data": data.__dict__
            }
        return {"total_equity": 0}

    async def get_positions(self) -> Dict[str, Any]:
        """
        Fetches user positions.
        """
        resp = await self.sdk_client.account.get_positions()
        
        # CRITICAL: Raise on non-OK status to avoid silent failures
        if hasattr(resp, "status") and resp.status != "OK":
            error_msg = getattr(resp, "error", str(resp))
            raise RuntimeError(f"X10 Position Fetch Failed: {error_msg}")

        data = resp.data if resp.data else []
        return {"positions": [p.__dict__ for p in data]}

    async def place_market_order(self, market_name: str, side: str, size: str) -> Dict[str, Any]:
        """
        Places a market order on Extended (using a limit order with slippage).
        """
        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if not market:
             raise ValueError(f"Market {market_name} not found")
             
        # Get current mark price for slippage calculation
        mark_price = market.market_stats.mark_price
        
        is_buy = side.upper() == "BUY" or side.upper() == "LONG"
        order_side = OrderSide.BUY if is_buy else OrderSide.SELL
        
        # Apply 0.5% slippage (Mainnet standard for Market-style execution)
        if is_buy:
            price = mark_price * Decimal("1.005")
        else:
            price = mark_price * Decimal("0.995")
            
        # Strict Quantization using min_price_change
        tick = getattr(market.trading_config, 'min_price_change', Decimal("0.01"))
        if not isinstance(tick, Decimal): tick = Decimal(str(tick))
        
        # Ensure input is Decimal
        if not isinstance(price, Decimal): price = Decimal(str(price))
        
        # Quantize Price
        price = (price / tick).quantize(Decimal("1")) * tick
        if price <= 0: price = tick
        
        # Use explicit price_precision from trading_config
        p_decs = market.trading_config.price_precision
        price_str = f"{price:.{p_decs}f}"
        # .normalize() removes trailing zeros which can trigger "Invalid price value" on some assets
        price_val = Decimal(price_str).normalize()

        # Quantize Size String (Avoid .0 if step is 1)
        s_step = Decimal(str(market.trading_config.min_order_size_change))
        s_val = Decimal(size)
        s_quant = (s_val / s_step).quantize(Decimal("1"), rounding="ROUND_DOWN") * s_step
        
        # Determine size decimals
        s_decs = abs(s_step.as_tuple().exponent) if s_step.as_tuple().exponent < 0 else 0
        size_str = f"{s_quant:.{s_decs}f}"
            
        resp = await self.sdk_client.place_order(
            market_name=market_name,
            amount_of_synthetic=Decimal(size_str),
            price=price_val,
            side=order_side,
            time_in_force=TimeInForce.IOC # Market order behavior
        )
        
        # CRITICAL: Raise exception on non-OK status to trigger terminal retry loop
        if hasattr(resp, "status") and resp.status != "OK":
            error_msg = getattr(resp, "error", str(resp))
            logger.error(f"X10 Order Failed: {error_msg}")
            raise RuntimeError(f"X10 API Error: {error_msg}")

        return resp.data.__dict__ if hasattr(resp, "data") and resp.data else {}

    async def get_funding_rate(self, market_name: str) -> Decimal:
        """
        Fetches the latest funding rate for a market.
        Uses markets_dict cache if available.
        """
        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if market and hasattr(market, "market_stats"):
            return market.market_stats.funding_rate
        return Decimal("0")

    async def execute_market_order_smart(
        self,
        market_name: str,
        side: str, 
        size: float,
        force_slippage: float = None,
        reduce_only: bool = False
    ) -> Dict[str, Any]:
        """
        Robust market order using GTT + polling instead of IOC.
        IOC fails on illiquid markets because orders cancel instantly with 0 fills.
        GTT orders stay on the book and we poll for fills.
        """
        from datetime import datetime, timedelta
        
        order_side = OrderSide.BUY if side.upper() == "BUY" else OrderSide.SELL
        diagnostics = {'attempts': [], 'final_state': None}
        
        # Slippage tiers with longer timeout for patient execution
        if force_slippage is not None:
            s_val = Decimal(str(force_slippage))
            tiers = [{'name': 'FORCE', 'slippage_b': Decimal("1") + s_val, 'slippage_s': Decimal("1") - s_val, 'timeout': 120, 'raw_s': force_slippage}]
        else:
            tiers = [
                {'name': 'MARKET', 'slippage_b': Decimal("1.005"), 'slippage_s': Decimal("0.995"), 'timeout': 5, 'raw_s': 0.005},       # 0.5% slippage, 5s (Aggressive for hedging)
                {'name': 'AGGRESSIVE', 'slippage_b': Decimal("1.015"), 'slippage_s': Decimal("0.985"), 'timeout': 10, 'raw_s': 0.015}, # 1.5% slippage, 10s
                {'name': 'PANIC', 'slippage_b': Decimal("1.03"), 'slippage_s': Decimal("0.97"), 'timeout': 20, 'raw_s': 0.03},       # 3% slippage, 20s
                {'name': 'EXTREME', 'slippage_b': Decimal("1.05"), 'slippage_s': Decimal("0.95"), 'timeout': 30, 'raw_s': 0.05},     # 5% slippage, 30s
            ]
        
        remaining_size = Decimal(str(size))
        total_filled = Decimal("0")
        last_order_id = "unknown"
        accepted_orders = 0

        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if not market:
            return {
                'success': False,
                'reason': f'MARKET_NOT_FOUND: {market_name}',
                'diagnostics': diagnostics,
                'action': 'CHECK_MARKET_NAME'
            }

        # HFT OPTIMIZATION: Pre-compute market constants outside the hot loop
        p_decs = market.trading_config.price_precision
        tick_val = getattr(market.trading_config, 'min_price_change', Decimal("0.01"))
        tick = tick_val if isinstance(tick_val, Decimal) else Decimal(str(tick_val))
        
        min_size = Decimal(str(getattr(market.trading_config, 'min_order_size', 0)))
        step_val = market.trading_config.min_order_size_change
        s_step = step_val if isinstance(step_val, Decimal) else Decimal(str(step_val))
        s_decs = abs(s_step.as_tuple().exponent) if s_step.as_tuple().exponent < 0 else 0

        for tier in tiers:
            if remaining_size <= Decimal("0"):
                break
                
            attempt_log = {'tier': tier['name'], 'target_size': float(remaining_size), 'error': None}
            
            try:
                # Use a shared short-lived fresh snapshot so concurrent hedges do not
                # all refetch the full market list independently.
                fresh_market = await self._get_execution_market(market_name, freshness_ttl=0.5) or market
                mark_price = fresh_market.market_stats.mark_price
                
                # Apply aggressive slippage
                if order_side == OrderSide.BUY:
                    price = mark_price * tier['slippage_b']
                else:
                    price = mark_price * tier['slippage_s']
                
                # Quantize price
                price = (price / tick).quantize(Decimal("1")) * tick
                if price <= 0: price = tick
                
                price_str = f"{price:.{p_decs}f}"
                price_val = Decimal(price_str).normalize()
                
                # Quantize size - use min_order_size as floor
                s_quant = (remaining_size / s_step).quantize(Decimal("1"), rounding="ROUND_DOWN") * s_step
                
                # Ensure we meet minimum order size
                if s_quant < min_size:
                    logger.warning(f"Order size {s_quant} for {market_name} is below minimum {min_size}. Skipping.")
                    break # Too small to fill
                
                size_str = f"{s_quant:.{s_decs}f}"
                
                logger.info(f"Extended GTT Order: {tier['name']} {order_side.name} {size_str} @ {price_val} (slippage {tier['raw_s']*100}%)")
                
                # Place GTT order with 5 minute expiry (must be timezone-aware UTC)
                from datetime import timezone
                expire_time = datetime.now(timezone.utc) + timedelta(seconds=300)
                
                resp = await self.sdk_client.place_order(
                    market_name=market_name,
                    amount_of_synthetic=Decimal(size_str),
                    price=price_val,
                    side=order_side,
                    time_in_force=TimeInForce.GTT,
                    expire_time=expire_time,
                    reduce_only=reduce_only
                )
                
                if hasattr(resp, "status") and resp.status != "OK":
                    attempt_log['error'] = str(getattr(resp, "error", resp))
                    attempt_log['placement_status'] = getattr(resp, "status", "ERROR")
                    diagnostics['attempts'].append(attempt_log)
                    continue

                order_data = resp.data
                order_id = getattr(order_data, 'id', 'unknown')
                last_order_id = order_id
                accepted_orders += 1
                attempt_log['order_id'] = order_id
                logger.info(f"Extended order placed: {order_id}")
                
                # Poll for fill - track cumulative fill from order status
                # HARDENING: Initial fast poll (100ms) for sub-second hedging
                poll_interval = 0.1 
                poll_count = int(tier['timeout'] / poll_interval)
                order_filled = Decimal("0")  # Track fill for THIS order
                
                for _ in range(poll_count):
                    await asyncio.sleep(poll_interval)
                    
                    try:
                        status_resp = await self.sdk_client.account.get_order_by_id(order_id)
                        if status_resp and status_resp.data:
                            order_status = status_resp.data
                            order_filled = Decimal(str(getattr(order_status, 'filled_amount_of_synthetic', 0)))
                            status_str = getattr(order_status, 'status', 'UNKNOWN')
                            
                            logger.info(f"Extended order {order_id}: status={status_str}, filled={order_filled}/{size_str}")
                            
                            if status_str == 'FILLED':
                                order_filled = await self._reconcile_terminal_fill(
                                    order_id=order_id,
                                    expected_size=Decimal(size_str),
                                    initial_filled=order_filled,
                                )
                                
                                # Fully filled - update totals and return success
                                total_filled += order_filled
                                remaining_size -= order_filled
                                attempt_log['filled'] = float(order_filled)
                                diagnostics['attempts'].append(attempt_log)
                                return {
                                    'success': True,
                                    'order_id': order_id,
                                    'filled_size': float(total_filled),
                                    'tier_used': tier['name'],
                                    'diagnostics': diagnostics
                                }
                            
                            if status_str in ['CANCELLED', 'EXPIRED', 'REJECTED']:
                                attempt_log['terminal_status'] = status_str
                                attempt_log['status_reason'] = getattr(order_status, 'status_reason', None)
                                break
                                
                    except Exception as poll_err:
                        attempt_log['last_poll_error'] = str(poll_err)
                        logger.warning(f"Poll error: {poll_err}")
                
                # Cancel if still open after timeout
                try:
                    await self.sdk_client.orders.cancel_order(order_id)
                    logger.info(f"Cancelled order {order_id} after timeout")
                except Exception as cancel_err:
                    logger.warning(f"Cancel error (may already be filled/cancelled): {cancel_err}")
                
                # Get final fill amount after cancel
                try:
                    final_resp = await self.sdk_client.account.get_order_by_id(order_id)
                    if final_resp and final_resp.data:
                        order_filled = Decimal(str(getattr(final_resp.data, 'filled_amount_of_synthetic', 0)))
                        attempt_log['final_status'] = getattr(final_resp.data, 'status', None)
                        attempt_log['final_status_reason'] = getattr(final_resp.data, 'status_reason', None)
                except:
                    pass
                
                # Update totals with this order's fill
                total_filled += order_filled
                remaining_size -= order_filled
                attempt_log['filled'] = float(order_filled)
                diagnostics['attempts'].append(attempt_log)
                
                if remaining_size <= Decimal("0"):
                    return {
                        'success': True,
                        'order_id': order_id,
                        'filled_size': float(total_filled),
                        'tier_used': tier['name'],
                        'diagnostics': diagnostics
                    }
                else:
                    logger.warning(f"Extended tier {tier['name']} partial: filled {order_filled}, remaining {remaining_size}")
                    
            except Exception as e:
                attempt_log['error'] = str(e)
                diagnostics['attempts'].append(attempt_log)
                logger.error(f"Extended smart order tier {tier['name']} failed: {e}")
                await asyncio.sleep(1)

        # Circuit breaker
        summary = self._summarize_smart_order_failure(
            market_name=market_name,
            accepted_orders=accepted_orders,
            total_filled=total_filled,
            remaining_size=remaining_size,
            diagnostics=diagnostics,
        )
        diagnostics['final_state'] = summary['final_state']
        diagnostics['accepted_orders'] = accepted_orders
        diagnostics['total_filled'] = float(total_filled)
        diagnostics['remaining_size'] = float(remaining_size)
        asset = market_name.split('-')[0].lower()
        
        return {
            'success': total_filled > 0,
            'order_id': last_order_id,
            'filled_size': float(total_filled),
            'remaining_size': float(remaining_size),
            'reason': summary['reason'],
            'diagnostics': diagnostics,
            'action': summary['action'],
            'suggested_fix': summary['suggested_fix'] or f"Use /close_force {asset} if exposure remains.",
            'last_error': summary['last_error'],
        }

    async def execute_hybrid_market_order(self, market_name: str, side: str, size: float) -> Dict[str, Any]:
        """
        🚀 Hybrid Fast-Track:
        1. Attempt high-speed IOC with 1.5x dynamic spread slippage.
        2. Fallback to robust Smart GTT if IOC fails/cancels with 0 fill.
        """
        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if not market:
            return {"success": False, "reason": "MARKET_NOT_FOUND"}

        # 1. DYNAMIC SLIPPAGE CALCULATION (1.5x Spread)
        bid = float(market.market_stats.bid_price)
        ask = float(market.market_stats.ask_price)
        if bid <= 0 or ask <= 0:
            # Fallback to 0.5% if book is empty/stale
            logger.warning(f"⚠️ Empty/Stale Book for {market_name}. Falling back to 0.5% slippage.")
            dynamic_slip = 0.005
        else:
            mid = (bid + ask) / 2
            spread_pct = (ask - bid) / mid
            dynamic_slip = max(0.0005, spread_pct * 1.5) # Min 5bps floor
        
        # 2. FAST-TRACK ATTEMPT (IOC)
        logger.info(f"⚡ FAST-TRACK IOC: {side} {size} {market_name} | Slip: {dynamic_slip*100:.2f}%")
        
        try:
            # Note: place_market_order internally uses IOC and 0.5% slip.
            # We override its core logic here for DYNAMIC slippage.
            is_buy = side.upper() == "BUY"
            order_side = OrderSide.BUY if is_buy else OrderSide.SELL
            mark_price = market.market_stats.mark_price
            
            slippage_factor = Decimal(str(1 + dynamic_slip)) if is_buy else Decimal(str(1 - dynamic_slip))
            raw_price = mark_price * slippage_factor
            
            # Quantize Price
            tick = getattr(market.trading_config, 'min_price_change', Decimal("0.01"))
            price = (raw_price / tick).quantize(Decimal("1")) * tick
            price_val = Decimal(f"{price:.{market.trading_config.price_precision}f}").normalize()
            
            # Quantize Size
            s_step = Decimal(str(market.trading_config.min_order_size_change))
            s_quant = (Decimal(str(size)) / s_step).quantize(Decimal("1"), rounding="ROUND_DOWN") * s_step
            s_decs = abs(s_step.as_tuple().exponent) if s_step.as_tuple().exponent < 0 else 0
            size_str = f"{s_quant:.{s_decs}f}"

            start_time = time.perf_counter()
            resp = await self.sdk_client.place_order(
                market_name=market_name,
                amount_of_synthetic=Decimal(size_str),
                price=price_val,
                side=order_side,
                time_in_force=TimeInForce.IOC
            )
            rtt = (time.perf_counter() - start_time) * 1000
            
            if hasattr(resp, "status") and resp.status == "OK":
                order_id = getattr(resp.data, 'id', 'ok')
                
                # Wait for indexer to report fill if it was IOC
                # [EXPERT FIX]: Poll indexer to combat API latency
                fill_amount = 0.0
                terminal_status_reached = False
                
                for _ in range(25): # Max 5 seconds wait (0.2s * 25)
                    await asyncio.sleep(0.2)
                    try:
                        status_resp = await self.sdk_client.account.get_order_by_id(order_id)
                        if status_resp and status_resp.data:
                            status_str = getattr(status_resp.data, 'status', '').upper()
                            fill_amount = float(getattr(status_resp.data, 'filled_amount_of_synthetic', 0))
                            
                            # Treat anything not explicitly open/pending as terminal to prevent zombie hangs
                            if status_str not in ["OPEN", "PENDING"]:
                                terminal_status_reached = True
                                break
                    except Exception as e:
                        logger.warning(f"⚠️ Indexer polling error: {e}")
                        # Continue polling on transient HTTP errors

                if not terminal_status_reached:
                    logger.error(f"🚨 FAST-TRACK TIMEOUT: Indexer failed to resolve order {order_id} after 5s. Aborting fallback to prevent duplicates.")
                    return {
                        "success": False,
                        "order_id": order_id,
                        "filled_size": fill_amount,
                        "tier_used": "FAST_IOC_TIMEOUT",
                        "reason": "INDEXER_TIMEOUT_ABORT"
                    }
                
                if fill_amount >= size * 0.99:
                    logger.info(f"🚀 FAST-TRACK SUCCESS: {market_name} filled in {rtt:.0f}ms (IOC)")
                    return {
                        "success": True,
                        "order_id": order_id,
                        "filled_size": fill_amount,
                        "tier_used": "FAST_IOC",
                        "rtt_ms": rtt
                    }
                else:
                    remaining_size = size - fill_amount
                    if remaining_size <= 0:
                         return {
                            "success": True,
                            "order_id": order_id,
                            "filled_size": fill_amount,
                            "tier_used": "FAST_IOC",
                            "rtt_ms": rtt
                        }
                    logger.warning(f"⚠️ FAST-TRACK PARTIAL/EMPTY: {fill_amount}/{size}. Falling back to Smart GTT for {remaining_size}.")
                    # [EXPERT FIX]: Only pass the remaining_size to the fallback, avoiding duplicates
                    res_fallback = await self.execute_market_order_smart(market_name, side, remaining_size)
                    
                    # Merge the results to ensure total filled_size is reported correctly upstream
                    fallback_filled = res_fallback.get('filled_size', 0.0)
                    res_fallback['filled_size'] = fill_amount + fallback_filled
                    if fill_amount > 0:
                         res_fallback['tier_used'] = f"FAST_IOC_PARTIAL + {res_fallback.get('tier_used', 'GTT')}"
                    return res_fallback
            else:
                logger.warning(f"⚠️ FAST-TRACK REJECTED: {getattr(resp, 'error', 'Unknown')}. Falling back to Smart GTT.")

        except Exception as e:
            logger.error(f"❌ FAST-TRACK CRASHED: {e}. Falling back to Smart GTT.")

        # 3. SAFETY-TRACK FALLBACK (GTT)
        return await self.execute_market_order_smart(market_name, side, size)

    async def get_ticker(self, market_name: str) -> Dict[str, Any]:
        """
        Fetches the latest price for a market.
        """
        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if market and hasattr(market, "market_stats"):
            return {
                "last_price": float(market.market_stats.mark_price),
                "bid": float(market.market_stats.bid_price),
                "ask": float(market.market_stats.ask_price),
                "open_interest": float(market.market_stats.open_interest or 0)
            }
        return {"last_price": 0.0, "bid": 0.0, "ask": 0.0}

    async def get_instrument_precision(self, market_name: str) -> float:
        """
        Returns the step size (min_order_size_change) for the market.
        """
        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if market and hasattr(market, "trading_config"):
            return float(market.trading_config.min_order_size_change)
        return 0.0001 # Robust default

    async def get_instrument_min_size(self, market_name: str) -> float:
        """
        Returns the absolute minimum order size permitted for this market.
        (e.g., 0.01 for BNB-USD even if step is 0.001)
        """
        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if market and hasattr(market, "trading_config"):
            return float(market.trading_config.min_order_size)
        # Fallback to step size if min_order_size is missing
        return await self.get_instrument_precision(market_name)

    async def get_leverage_limit(self, market_name: str) -> int:
        """
        Returns the maximum permitted leverage for this market.
        """
        await self._ensure_markets()
        market = self.markets_dict.get(market_name)
        if market and hasattr(market, "trading_config"):
            return int(market.trading_config.max_leverage)
        return 10

    async def get_current_leverage(self, market_name: str) -> Optional[int]:
        """
        Returns the currently configured leverage for a market.
        """
        resp = await self.sdk_client.account.get_leverage(market_names=[market_name])
        data = resp.data if resp and getattr(resp, "data", None) else []
        for item in data:
            market = getattr(item, "market", None) or item.get("market")
            if market == market_name:
                leverage = getattr(item, "leverage", None)
                if leverage is None and isinstance(item, dict):
                    leverage = item.get("leverage")
                return int(Decimal(str(leverage)))
        return None

    async def update_leverage(self, market_name: str, leverage: int) -> Dict[str, Any]:
        """
        Updates leverage for a single Extended market.
        """
        resp = await self.sdk_client.account.update_leverage(
            market_name=market_name,
            leverage=Decimal(str(leverage)),
        )
        if hasattr(resp, "status") and resp.status != "OK":
            error_msg = getattr(resp, "error", str(resp))
            raise RuntimeError(f"Extended leverage update failed: {error_msg}")

        data = getattr(resp, "data", None)
        if data is None:
            return {"market": market_name, "leverage": leverage}

        if hasattr(data, "__dict__"):
            payload = dict(data.__dict__)
        elif isinstance(data, dict):
            payload = dict(data)
        else:
            payload = {"raw": str(data)}

        payload.setdefault("market", market_name)
        payload.setdefault("leverage", leverage)
        return payload

    async def close_position(self, market_name: str, size: float, side: str) -> Dict[str, Any]:
        """
        Closes a position by placing an opposing Market order.
        """
        close_side = "SELL" if side.upper() == "LONG" else "BUY"
        return await self.place_market_order(market_name, close_side, str(size))

    async def close_position_smart(
        self,
        market_name: str,
        size: float,
        side: str,
        prefer_maker: bool = False,
        force_slippage: float = None
    ) -> Dict[str, Any]:
        """
        Intelligent close with tiered slippage escalation.
        Uses execute_smart_order for robust fill verification.
        """
        close_side = "SELL" if side.upper() == "LONG" else "BUY"
        return await self.execute_market_order_smart(
            market_name=market_name,
            side=close_side,
            size=size,
            force_slippage=force_slippage,
            reduce_only=True  # Always reduce_only when closing
        )

    async def get_trades(self, market_name: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """
        Fetches user trade history.
        """
        market_names = [market_name] if market_name else []
        resp = await self.sdk_client.account.get_trades(market_names=market_names, limit=limit)
        data = resp.data if resp.data else []
        # Support both object and dict styles based on SDK version
        return [t.__dict__ if hasattr(t, "__dict__") else t for t in data]

    async def close(self):
        """
        Closes the underlying HTTP session.
        """
        # PerpetualTradingClient typically uses httpx or aiohttp. 
        # Inspecting imports: it uses something internal. 
        # If it has a close method, call it.
        if hasattr(self.sdk_client, "close"):
            await self.sdk_client.close()
        # If accessing underlying transport is needed:
        if hasattr(self.sdk_client, "client") and hasattr(self.sdk_client.client, "aclose"):
             await self.sdk_client.client.aclose()
