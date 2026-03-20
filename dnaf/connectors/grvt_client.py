import httpx
import time
import asyncio
import random
import logging
from contextlib import suppress
from decimal import Decimal
from typing import List, Dict, Any, Optional
from pysdk import grvt_raw_types as types
from pysdk.grvt_raw_async import GrvtRawAsync
from pysdk.grvt_raw_base import GrvtApiConfig, GrvtEnv
from pysdk.grvt_raw_signing import sign_order
from dnaf.auth.grvt import GRVTAuth

logger = logging.getLogger(__name__)

class GRVTClient:
    def __init__(self, auth: GRVTAuth):
        self.auth = auth
        self.trades_url = auth.trades_url
        
        # Initialize SDK Raw Client
        env = GrvtEnv.TESTNET if auth.env == "testnet" else GrvtEnv.PROD
        config = GrvtApiConfig(
            env=env,
            trading_account_id=auth.account_id,
            private_key=auth.private_key,
            api_key=auth.api_key,
            logger=logger
        )
        self.raw_client = GrvtRawAsync(config)
        self.instruments: Dict[str, types.Instrument] = {}
        self.funding_intervals: Dict[str, float] = {} # Cache for instrument intervals (in hours)
        self.lite_funding_cache: Dict[str, Dict[str, Any]] = {}
        
        # Phase 11: WebSocket Stream Manager
        # Phase 11: WebSocket Stream Manager
        from dnaf.connectors.grvt_stream import GRVTStreamManager
        self.stream_manager = GRVTStreamManager(env=env)
        
        # We need to perform an initial call to ensure auth cookies are populated
        # Only if strict auth is needed for funding streams
        self._stream_auth_task = asyncio.create_task(self._ensure_stream_auth())

    async def _ensure_stream_auth(self):
        """Ensures the stream manager has auth cookies."""
        try:
            session = getattr(self.raw_client, "_session", None)
            if session is None or session.closed:
                return

            # Force a cheap call to populate cookies if needed
            if not session.cookie_jar:
                await self.get_account_summary()

            session = getattr(self.raw_client, "_session", None)
            if session is None or session.closed:
                return

            gravity = None
            for cookie in session.cookie_jar:
                if cookie.key == "gravity":
                    gravity = cookie.value

            if gravity:
                self.stream_manager.set_auth(gravity, self.auth.account_id)
                # logger.info("Stream Manager Authenticated")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.warning(f"Failed to set stream auth: {e}")

    async def _ensure_instruments(self):
        if not self.instruments:
            resp = await self.raw_client.get_all_instruments_v1(types.ApiGetAllInstrumentsRequest())
            if not isinstance(resp, types.ApiGetAllInstrumentsResponse):
                 raise ValueError(f"Failed to fetch instruments: {resp}")
            self.instruments = {i.instrument: i for i in resp.result}

    async def get_instruments(self) -> List[str]:
        """
        Returns a list of all available instrument names.
        """
        await self._ensure_instruments()
        return list(self.instruments.keys())

    async def get_instrument_precision(self, instrument_name: str) -> float:
        """
        Returns the min_size (step size) for the instrument.
        """
        await self._ensure_instruments()
        inst = self.instruments.get(instrument_name)
        if inst:
            return float(inst.min_size)
        return 0.0001

    async def get_instrument_tick_size(self, instrument_name: str) -> float:
        """
        Returns the tick_size (price step) for the instrument.
        """
        await self._ensure_instruments()
        inst = self.instruments.get(instrument_name)
        if inst:
            return float(inst.tick_size)
        return 0.01

    async def get_balances(self) -> List[Dict[str, Any]]:
        """
        Fetches balances for the trading account.
        """
        summary = await self.get_account_summary()
        return summary.get("balances", [])

    async def get_positions(self) -> List[Dict[str, Any]]:
        """
        Fetches open positions for the trading account.
        """
        # We bypass the SDK's positions_v1 because it filters out hidden fields 
        # like cumulative_fee and cumulative_realized_funding_payment.
        resp = await self.raw_client._post(
            True, 
            self.raw_client.td_rpc + "/full/v1/positions", 
            types.ApiPositionsRequest(sub_account_id=self.auth.account_id)
        )
        if isinstance(resp, dict) and "result" in resp:
            return resp["result"]
            
        # CRITICAL: Do not return [] on error, as it will trigger false-hedge closes.
        error_msg = str(resp.get("error") if isinstance(resp, dict) else resp)
        raise RuntimeError(f"GRVT Position Fetch Failed: {error_msg}")

    async def get_order(self, order_id: Optional[str] = None, client_order_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Fetches status for a specific order by ID or client ID.
        Flattens the response for easier consumption.
        """
        params = {"sub_account_id": self.auth.account_id}
        if order_id: params["order_id"] = order_id
        if client_order_id: params["client_order_id"] = client_order_id
        
        resp = await self.raw_client.get_order_v1(types.ApiGetOrderRequest(**params))
        if hasattr(resp, "result") and resp.result:
            result_dict = resp.result.__dict__.copy()
            # Flatten state fields
            if resp.result.state:
                state = resp.result.state
                result_dict['status'] = state.status.value if hasattr(state.status, 'value') else str(state.status)
                # traded_size is a list of strings for each leg
                if state.traded_size and len(state.traded_size) > 0:
                    result_dict['filled_size'] = float(state.traded_size[0])
                else:
                    result_dict['filled_size'] = 0.0
                
                if state.avg_fill_price and len(state.avg_fill_price) > 0:
                    result_dict['avg_price'] = float(state.avg_fill_price[0])
                else:
                    result_dict['avg_price'] = 0.0
            else:
                result_dict['status'] = "PENDING"
                result_dict['filled_size'] = 0.0
                
            return result_dict
        
        # If it's a GrvtError object, extract message
        if hasattr(resp, "message"):
            return {"error": f"{resp.code}: {resp.message}"}
            
        return {"error": str(resp)}

    async def get_account_summary(self) -> Dict[str, Any]:
        """
        Fetches account summary.
        """
        resp = await self.raw_client.sub_account_summary_v1(
            types.ApiSubAccountSummaryRequest(sub_account_id=self.auth.account_id)
        )
        if hasattr(resp, "result"):
            return resp.result.__dict__
        return {"error": str(resp)}

    async def place_limit_order(
        self,
        instrument_name: str,
        side: str,
        size: str,
        price: str,
        post_only: bool = True,
        expiration_seconds: int = 3600,
    ) -> Dict[str, Any]:
        """
        Places a limit order on GRVT.
        """
        await self._ensure_instruments()
        
        is_buying = side.upper() == "BUY" or side.upper() == "LONG"
        
        # Add metadata (for client order id)
        client_order_id = str(random.randint(2**63, 2**64 - 1))
        
        # Build order
        order = types.Order(
            sub_account_id=self.auth.account_id,
            time_in_force=types.TimeInForce.GOOD_TILL_TIME,
            post_only=post_only,
            legs=[
                types.OrderLeg(
                    instrument=instrument_name,
                    size=size,
                    is_buying_asset=is_buying,
                    limit_price=price
                )
            ],
            signature=types.Signature(
                signer="",
                r="",
                s="",
                v=0,
                nonce=int(time.time() * 1000) % (2**32),
                expiration=str(int(time.time() + max(1, int(expiration_seconds))) * 10**9) # nanoseconds
            ),
            metadata=types.OrderMetadata(client_order_id=client_order_id)
        )
        
        # Sign order
        signed_order = sign_order(
            order, 
            self.raw_client.config, 
            self.raw_client.account, 
            self.instruments
        )
        
        # Send order
        resp = await self.raw_client.create_order_v1(
            types.ApiCreateOrderRequest(order=signed_order)
        )
        
        if hasattr(resp, "result") and resp.result:
            res_dict = resp.result.__dict__.copy()
            # Ensure client_order_id is at top level for easy access
            if hasattr(resp.result, 'metadata') and resp.result.metadata:
                res_dict['client_order_id'] = resp.result.metadata.client_order_id
            else:
                res_dict['client_order_id'] = client_order_id
            return res_dict
            
        return {"error": str(resp)}

    async def cancel_order(self, order_id: Optional[str] = None, client_order_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Cancels an order on GRVT by ID or client ID.
        """
        resp = await self.raw_client.cancel_order_v1(
            types.ApiCancelOrderRequest(
                sub_account_id=self.auth.account_id,
                order_id=order_id,
                client_order_id=client_order_id
            )
        )
        return {"result": str(resp)}

    async def fetch_lite_funding_rates(self):
        """
        Fetches the latest funding rates from the Lite API comparison endpoint.
        This provides batch updates for all instruments with explicit intervals.
        """
        url = 'https://market-data.grvt.io/lite/v1/live_funding_rate_comparison'
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(url, json={}, timeout=10.0)
                response.raise_for_status()
                data = response.json()
                
                items = data.get('e', [])
                for item in items:
                    instr = item.get('i')
                    interval = item.get('fi', 8)
                    grvt_entry = next((r for r in item.get('fr', []) if r.get('e') == 'grvt'), None)
                    
                    if grvt_entry:
                        raw_rate = grvt_entry.get('fr', 0.0)
                        # Store in cache
                        self.lite_funding_cache[instr] = {
                            "rate": float(raw_rate) / 100.0, # Convert percentage to ratio
                            "interval": int(interval),
                            "timestamp": time.time()
                        }
        except Exception as e:
            logger.error(f"Failed to fetch lite funding rates: {e}")

    async def get_funding_rate(self, instrument_name: str) -> Optional[Dict[str, Any]]:
        """
        Returns real-time funding metadata: {'rate': float, 'interval': int}.
        Returns None if not available yet.
        """
        # Phase 12: Lite API Batch Cache
        data = self.lite_funding_cache.get(instrument_name)
        if data is not None:
             return data
        
        # Phase 11: WebSocket Cache (Fallback)
        data = self.stream_manager.funding_cache.get(instrument_name)
        if data is not None:
             return data
        
        return None

    async def get_funding_payments(self, limit: int = 100) -> List[Dict[str, Any]]:
        """
        Fetches funding payment history for the sub-account.
        """
        try:
            resp = await self.raw_client.funding_payment_history_v1(
                types.ApiFundingPaymentHistoryRequest(
                    sub_account_id=self.auth.account_id,
                    limit=limit
                )
            )
            if hasattr(resp, "result"):
                return [f.__dict__ for f in resp.result]
        except Exception as e:
            logger.error(f"Error fetching GRVT funding history: {e}")
        return []

    async def get_ticker(self, instrument_name: str) -> Dict[str, Any]:
        """
        Fetches the latest price for an instrument including Mark and Index for funding calc.
        """
        try:
            # SDK method is ticker_v1
            resp = await self.raw_client.ticker_v1(
                types.ApiTickerRequest(instrument=instrument_name)
            )
            if hasattr(resp, "result") and resp.result:
                return {
                    "last_price": float(resp.result.last_price),
                    "bid": float(resp.result.best_bid_price),
                    "ask": float(resp.result.best_ask_price),
                    "mark_price": float(resp.result.mark_price),
                    "index_price": float(resp.result.index_price),
                    "open_interest": float(resp.result.open_interest or 0)
                }
        except Exception as e:
            logger.error(f"Failed to fetch ticker for {instrument_name}: {e}")
            
        return {"last_price": 0.0, "bid": 0.0, "ask": 0.0, "mark_price": 0.0, "index_price": 0.0}

    async def close_position(self, instrument_name: str, size: float, side: str, maker_only: bool = False) -> Dict[str, Any]:
        """
        Closes a position by placing an opposing order. 
        If maker_only=True, uses post_only=True and targets book side for rebates.
        """
        close_side = "SELL" if side.upper() == "LONG" else "BUY"
        
        # Get ticker
        ticker = await self.get_ticker(instrument_name)
        bid = ticker.get('bid', 0.0)
        ask = ticker.get('ask', 0.0)
        last = ticker.get('last_price', 0.0)
        
        price = 0.0
        if maker_only:
            # Target the "Good Side" of the book to ensure Maker status
            if close_side == "BUY":
                price = bid if bid > 0 else (last * 0.999) # Below last if no bid
            else: # SELL
                price = ask if ask > 0 else (last * 1.001) # Above last if no ask
        else:
            # Market-style (Taker)
            if close_side == "BUY":
                base_price = ask if ask > 0 else last
                if base_price > 0:
                    price = base_price * 1.002 # 0.2% Slippage
            else: # SELL
                base_price = bid if bid > 0 else last
                if base_price > 0:
                    price = base_price * 0.998 # 0.2% Slippage

        if price <= 0:
            raise ValueError(f"Cannot determine close price for {instrument_name} (Book & Last are 0).")

        # Quantize Price accurately using Tick Size
        tick = await self.get_instrument_tick_size(instrument_name)
        if tick > 0:
            import math
            price = round(price / tick) * tick
            decimals = max(0, int(-math.log10(tick))) if tick < 1 else 0
            price_str = f"{price:.{decimals}f}"
        else:
            price_str = str(round(price, 2))

        return await self.place_limit_order(
            instrument_name=instrument_name,
            side=close_side,
            size=str(size),
            price=price_str,
            post_only=maker_only # Capture rebates if maker_only is checked
        )

    async def close_position_smart(
        self, 
        instrument_name: str, 
        size: float, 
        side: str,
        prefer_maker: bool = False,
        force_slippage: float = None
    ) -> Dict[str, Any]:
        """
        Intelligent close with tiered escalation and failure diagnosis.
        
        Tiers:
            1. MAKER: Post-only limit at spread (10s timeout)
            2. MARKET: Limit with 0.5% slippage (10s timeout)
            3. AGGRESSIVE: Limit with 1.5% slippage (5s timeout)
            4. CIRCUIT_BREAKER: Stop and return diagnostics for human
        
        Args:
            instrument_name: The instrument to close
            size: Position size to close
            side: Current position side (LONG or SHORT)
            prefer_maker: If True, starts at Tier 1, else starts at Tier 2
            force_slippage: If provided, skip tiers and use this slippage (for /close_force)
        
        Returns:
            On success: {'success': True, 'order_id': ..., 'avg_price': ..., 'tier_used': str}
            On failure: {'success': False, 'reason': str, 'diagnostics': dict, 'action': str}
        """
        import math
        
        close_side = "SELL" if side.upper() == "LONG" else "BUY"
        diagnostics = {'attempts': [], 'ticker_snapshots': [], 'final_state': None}
        
        # Define execution tiers
        if force_slippage is not None:
            # Force mode: single tier with specified slippage
            tiers = [{'name': 'FORCE', 'slippage': force_slippage, 'post_only': False, 'timeout': 15, 'retries': 1}]
        elif prefer_maker:
            # MAKER mode: Infinite Patience strategy.
            # We stay on the book for up to 24 hours to generate maker fees.
            # Only retry if placement is rejected immediately (to stay at spread).
            tiers = [
                {'name': 'MAKER', 'slippage': 0.0, 'post_only': True, 'timeout': 86400, 'retries': 5},
            ]
        else:
            # MARKET mode: tiered escalation
            tiers = [
                {'name': 'MARKET', 'slippage': 0.005, 'post_only': False, 'timeout': 10, 'retries': 1},
                {'name': 'AGGRESSIVE', 'slippage': 0.015, 'post_only': False, 'timeout': 5, 'retries': 1},
            ]
        
        tick = await self.get_instrument_tick_size(instrument_name)
        
        for tier in tiers:
            max_retries = tier.get('retries', 1)
            
            for retry in range(max_retries):
                attempt_log = {'tier': tier['name'], 'retry': retry + 1, 'order_id': None, 'status': None, 'error': None}
                
                try:
                    # Get fresh ticker for each retry
                    ticker = await self.get_ticker(instrument_name)
                    diagnostics['ticker_snapshots'].append({
                        'tier': tier['name'],
                        'retry': retry + 1,
                        'bid': ticker.get('bid', 0),
                        'ask': ticker.get('ask', 0),
                        'last': ticker.get('last_price', 0)
                    })
                    
                    bid = ticker.get('bid', 0.0)
                    ask = ticker.get('ask', 0.0)
                    last = ticker.get('last_price', 0.0)
                    
                    # Calculate price based on tier
                    if tier['post_only']:
                        # Maker: join the spread
                        price = bid if close_side == "BUY" else ask
                        if price <= 0:
                            price = last * (0.999 if close_side == "BUY" else 1.001)
                    else:
                        # Market/Aggressive: cross the spread with slippage
                        if close_side == "BUY":
                            base = ask if ask > 0 else last
                            price = base * (1 + tier['slippage'])
                        else:
                            base = bid if bid > 0 else last
                            price = base * (1 - tier['slippage'])
                    
                    if price <= 0:
                        attempt_log['error'] = 'ZERO_PRICE'
                        diagnostics['attempts'].append(attempt_log)
                        continue
                    
                    # Quantize price
                    if tick > 0:
                        price = round(price / tick) * tick
                        decimals = max(0, int(-math.log10(tick))) if tick < 1 else 0
                        price_str = f"{price:.{decimals}f}"
                    else:
                        price_str = str(round(price, 2))
                    
                    # Place order
                    expiration_seconds = max(int(tier['timeout']) + 30, 60)
                    res = await self.place_limit_order(
                        instrument_name=instrument_name,
                        side=close_side,
                        size=str(size),
                        price=price_str,
                        post_only=tier['post_only'],
                        expiration_seconds=expiration_seconds,
                    )
                    
                    if 'error' in res:
                        attempt_log['error'] = res['error']
                        diagnostics['attempts'].append(attempt_log)
                        continue
                    
                    order_id = res.get('order_id')
                    client_order_id = res.get('client_order_id')
                    attempt_log['order_id'] = order_id or client_order_id
                    
                    # Poll for fill
                    start_time = time.time()
                    while (time.time() - start_time) < tier['timeout']:
                        await asyncio.sleep(1)
                        
                        status = await self.get_order(order_id=order_id, client_order_id=client_order_id)
                        
                        if 'error' in status:
                            # API error during poll - retry poll
                            continue
                        
                        order_status = status.get('status', '')
                        filled_size = status.get('filled_size', 0)
                        
                        if order_status == 'FILLED':
                            diagnostics['final_state'] = status
                            return {
                                'success': True,
                                'order_id': order_id or client_order_id,
                                'avg_price': status.get('avg_price', price),
                                'filled_size': filled_size,
                                'tier_used': tier['name']
                            }
                        
                        if order_status in ['CANCELLED', 'REJECTED', 'EXPIRED']:
                            attempt_log['status'] = order_status
                            attempt_log['error'] = status.get('reject_reason', 'Unknown rejection')
                            break
                    
                    # Timeout - cancel stale order and retry with fresh price
                    if attempt_log['status'] is None:
                        attempt_log['status'] = 'TIMEOUT'
                        try:
                            await self.cancel_order(order_id=order_id, client_order_id=client_order_id)
                        except:
                            pass  # Best effort cancel
                        
                        if tier['name'] == 'MAKER':
                            # If we waited the full 5 minutes and didn't fill, don't retry.
                            # Trigger circuit breaker for human review.
                            diagnostics['attempts'].append(attempt_log)
                            break
                    
                    diagnostics['attempts'].append(attempt_log)
                    
                except Exception as e:
                    attempt_log['error'] = str(e)
                    diagnostics['attempts'].append(attempt_log)
                    logger.error(f"Tier {tier['name']} retry {retry+1} failed: {e}")
        
        # All tiers exhausted - circuit breaker
        diagnostics['final_state'] = 'CIRCUIT_BREAKER'
        
        # Generate suggested fix based on diagnostics
        suggested_fix = self._suggest_close_fix(diagnostics, instrument_name, size, side)
        
        return {
            'success': False,
            'reason': 'ALL_TIERS_EXHAUSTED',
            'diagnostics': diagnostics,
            'action': 'HUMAN_REQUIRED',
            'suggested_fix': suggested_fix
        }
    
    def _suggest_close_fix(self, diagnostics: Dict, instrument: str, size: float, side: str) -> str:
        """Analyzes diagnostics and suggests next action."""
        attempts = diagnostics.get('attempts', [])
        
        # Check for common patterns
        all_timeout = all(a.get('status') == 'TIMEOUT' for a in attempts)
        has_rejection = any('REJECT' in str(a.get('error', '')) for a in attempts)
        has_zero_price = any(a.get('error') == 'ZERO_PRICE' for a in attempts)
        
        if has_zero_price:
            return f"Market appears closed or illiquid. Check if {instrument} is trading."
        
        if has_rejection:
            return "Orders rejected - check margin/position size."
        
        if all_timeout:
            last_snap = diagnostics.get('ticker_snapshots', [{}])[-1]
            return f"Orders not filling - market may be thin. Last bid/ask: {last_snap.get('bid')}/{last_snap.get('ask')}. Try /close_force {instrument.split('_')[0].lower()}"
        
        return f"Use /close_force {instrument.split('_')[0].lower()} for max slippage (3%)"

    async def get_leverage_limit(self, instrument_name: str) -> int:
        """
        Returns the maximum permitted leverage for this instrument.
        """
        await self._ensure_instruments()
        inst = self.instruments.get(instrument_name)
        if inst:
            # GRVT typically encodes max leverage or margin requirements
            # Mocking here as 20x for most pairs on testnet if not explicit
            return 20
        return 10
    async def get_trades(self, instrument: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        """
        Fetches trade history. If instrument is None, fetches for all instruments via fill_history.
        """
        if instrument:
            resp = await self.raw_client.trade_history_v1(
                types.ApiTradeHistoryRequest(instrument=instrument, limit=limit)
            )
            if hasattr(resp, "result"):
                return [t.__dict__ for t in resp.result]
        else:
            # Fetch for all instruments using fill_history
            resp = await self.raw_client.fill_history_v1(
                types.ApiFillHistoryRequest(
                    sub_account_id=self.auth.account_id,
                    limit=limit
                )
            )
            if hasattr(resp, "result"):
                return [t.__dict__ for t in resp.result]
        return []

    async def close(self):
        """
        Closes the underlying HTTP session.
        """
        task = getattr(self, "_stream_auth_task", None)
        if task and not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        self._stream_auth_task = None

        if hasattr(self.raw_client, "close"):
            await self.raw_client.close()

        session = getattr(self.raw_client, "_session", None)
        if session and not session.closed:
            await session.close()
        if hasattr(self.raw_client, "_session"):
            self.raw_client._session = None
