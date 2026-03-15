
import asyncio
import json
import logging
import traceback
import time
from typing import Dict, List, Optional, Any, Callable, Union
from pysdk.grvt_ccxt_ws import GrvtCcxtWS, WS_READ_TIMEOUT
from pysdk.grvt_ccxt_env import GrvtEnv, GrvtWSEndpointType

logger = logging.getLogger(__name__)

class GrvtCcxtWSCustom(GrvtCcxtWS):
    """
    Subclass of GrvtCcxtWS that exposes RPC responses.
    """
    def __init__(self, env: GrvtEnv, loop: Optional[asyncio.AbstractEventLoop] = None, parameters: dict = {}):
        if loop is None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                loop = asyncio.get_event_loop()
        super().__init__(env=env, loop=loop, parameters=parameters)
        self.rpc_responses: Dict[int, dict] = {} # ID -> Result
        self._shutdown = False

    async def close(self):
        self._shutdown = True
        for endpoint_type in GrvtWSEndpointType:
            ws_obj = self.ws.get(endpoint_type)
            if ws_obj is not None and hasattr(ws_obj, "close"):
                try:
                    await self._close_connection(endpoint_type)
                except Exception:
                    logger.debug("Ignoring websocket close error during cleanup", exc_info=True)
        if hasattr(self, "_session") and self._session is not None:
            try:
                await self._session.close()
            finally:
                self._session = None

    def set_auth(self, gravity_token: str, account_id: str):
        self._cookie = {
            "gravity": gravity_token,
        }
        self._trading_account_id = account_id
        # Also set X-Grvt-Account-Id in headers as some endpoints require it
        self._cookie["X-Grvt-Account-Id"] = account_id

    async def _read_messages(self, grvt_endpoint_type: GrvtWSEndpointType):
        """
        Overridden loop to capture RPC responses and reliably dispatch stream messages.
        """
        import websockets.exceptions
        FN = f"{self._clsname} _read_messages {grvt_endpoint_type.value}"
        while not self._shutdown:
            if self.is_connection_open(grvt_endpoint_type):
                try:
                    response = await asyncio.wait_for(
                        self.ws[grvt_endpoint_type].recv(), timeout=WS_READ_TIMEOUT
                    )
                    messages = json.loads(response)
                    logger.debug(f"raw_ws_msg: {messages}")
                    
                    # Normalize to list for uniform processing
                    if not isinstance(messages, list):
                        messages = [messages]

                    for message in messages:
                        if "jsonrpc" in message and "id" in message and "result" in message:
                            self.rpc_responses[message["id"]] = message

                        # 2. BROADCAST HANDLING (Matching SDK Logic)
                        self._check_susbcribed_stream(grvt_endpoint_type, message)
                        
                        if "feed" in message or "data" in message:
                            stream_subscribed: str | None = message.get("stream")
                            # Some messages use 'selector', others use 'feed' for the account/instrument ID
                            selector = message.get("selector") or message.get("feed")
                            if isinstance(selector, list):
                                selector = selector[0] if selector else None
                            
                            if stream_subscribed and selector:
                                # 1. Direct/Fuzzy Callback Dispatch
                                stream_callbacks = self.callbacks[grvt_endpoint_type].get(stream_subscribed, {})
                                callback = stream_callbacks.get(selector)
                                
                                if not callback:
                                    # Fuzzy Matching: Handle case where message selector is more specific than subscription
                                    # e.g. Subscribed to AccountID, message is AccountID-Asset
                                    for sub_key, sub_cb in stream_callbacks.items():
                                        if selector.startswith(sub_key):
                                            callback = sub_cb
                                            break
                                
                                # 2. Fallback: Check without 'v1.' prefix if still not found
                                if not callback and stream_subscribed.startswith("v1."):
                                    base_stream = stream_subscribed[3:]
                                    stream_callbacks = self.callbacks[grvt_endpoint_type].get(base_stream, {})
                                    callback = stream_callbacks.get(selector)
                                    if not callback:
                                        for sub_key, sub_cb in stream_callbacks.items():
                                            if selector.startswith(sub_key):
                                                callback = sub_cb
                                                break

                                handled_by_ticker_callback = False
                                if callback:
                                    # logger.info(f"🎯 Dispatching to callback for {stream_subscribed} | {selector}")
                                    if asyncio.iscoroutinefunction(callback):
                                        asyncio.create_task(callback(message))
                                    else:
                                        callback(message)
                                    
                                    # Update last message cache
                                    stream: str = self.get_non_versioned_stream(stream_subscribed)
                                    self._last_message[stream] = message
                                else:
                                    if "ticker" in stream_subscribed and hasattr(self, "ticker_callback") and self.ticker_callback:
                                        handled_by_ticker_callback = True
                                    if not handled_by_ticker_callback:
                                        logger.warning(f"⚠️ No callback found for stream={stream_subscribed}, selector={selector}")
                                        logger.debug(f"Available callbacks for {grvt_endpoint_type.value}: {list(self.callbacks[grvt_endpoint_type].keys())}")

                                # Legacy/Internal Dispatch for ticker_callback (Used by GRVTStreamManager)
                                if "ticker" in stream_subscribed:
                                    if hasattr(self, "ticker_callback") and self.ticker_callback:
                                         self.ticker_callback(message.get("data") or message.get("feed"))

                        elif "jsonrpc" in message:
                            # RPC Result/Error (ID already captured above if present)
                            pass
                        else:
                            self.logger.debug(f"{FN} Non-actionable message: {message}")
                    
                except (
                    websockets.exceptions.ConnectionClosedError,
                    websockets.exceptions.ConnectionClosedOK,
                ):
                    if self._shutdown:
                        break
                    self.logger.exception(f"{FN} connection closed")
                    await self._reconnect(grvt_endpoint_type)
                except asyncio.TimeoutError:
                    pass
                except Exception:
                    if self._shutdown:
                        break
                    self.logger.exception(f"{FN} connection failed")
                    await asyncio.sleep(1)
            else:
                await asyncio.sleep(2)


class GRVTStreamManager:
    """
    Manages persistent WebSocket connection for Streaming Ticker Data.
    Provides real-time price updates.
    """
    
    def __init__(self, env: GrvtEnv = GrvtEnv.PROD):
        self.env = env
        # Pass no loop, let GrvtCcxtWSCustom handle it resiliently
        self.ws_client = GrvtCcxtWSCustom(env=env, parameters={})
        # Attach callback
        self.ws_client.ticker_callback = self._on_ticker_update
        
        self.funding_cache: Dict[str, dict] = {} # Legacy fallback (Phase 11)
        self.active_instruments: List[str] = []
        self._subscribed_instruments: set[str] = set()
        self._market_data_connected = False
        self._running = False
        self._task = None

    def set_auth(self, token: str, account_id: str):
        self.ws_client.set_auth(token, account_id)

    async def update_instruments(self, instruments: List[str]):
        """Dynamically update subscribed instruments."""
        new_instruments = [i for i in instruments if i not in self.active_instruments]
        self.active_instruments = list(set(self.active_instruments + instruments))
        
        # Subscribe to new ones immediately
        for inst in new_instruments:
             await self._subscribe(inst)

    async def _subscribe(self, instrument: str):
        # Use SDK internal helper to constructing payload correctly
        # Switch back to Legacy endpoint as RPC returned 1100
        if instrument in self._subscribed_instruments:
            return
        try:
             # Try ticker.s + Rate Selector (Integer, no unit)
             # Ref: pysdk/grvt_raw_types.py line 932 (Snapshot: 500, 1000)
             selector = f"{instrument}@1000"
             
             await self.ws_client._subscribe_to_stream(
                 GrvtWSEndpointType.MARKET_DATA,
                 "v1.ticker.s", 
                 selector
             )
             self._subscribed_instruments.add(instrument)
             logger.info(f"Subscribed to {instrument} ticker (Legacy Helper)")
        except Exception as e:
            logger.error(f"Subscription Error: {e}")

    async def start(self, instruments: List[str]):
        """Starts streaming for the given instruments."""
        self.active_instruments = list(set(self.active_instruments + instruments))
        
        # Connect strictly to MARKET_DATA (Legacy) for Ticker
        # Note: Ticker streaming uses legacy MARKET_DATA endpoint.
        if not self.ws_client.is_connection_open(GrvtWSEndpointType.MARKET_DATA):
             await self.ws_client.connect_channel(GrvtWSEndpointType.MARKET_DATA)
             self._market_data_connected = True

        if not self._running:
            self._running = True
            self._task = asyncio.create_task(self._subscription_loop())

    async def start_private(self):
        """Ensures the private TRADE_DATA channel is connected."""
        if not self.ws_client.is_connection_open(GrvtWSEndpointType.TRADE_DATA):
             await self.ws_client.connect_channel(GrvtWSEndpointType.TRADE_DATA)
             logger.info("Connected to GRVT TRADE_DATA (Private) channel")

    async def stop(self):
        self._running = False
        self._market_data_connected = False
        self._subscribed_instruments.clear()
        self.ws_client._shutdown = True
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.ws_client.close()
        logger.info("Stopped stream manager")

    async def _subscription_loop(self):
        """Maintains subscriptions."""
        while self._running:
            try:
                connected = self.ws_client.is_endpoint_connected(GrvtWSEndpointType.MARKET_DATA)
                if not connected:
                    self._market_data_connected = False
                    self._subscribed_instruments.clear()
                    await asyncio.sleep(1)
                    continue

                if not self._market_data_connected:
                    self._market_data_connected = True
                    for inst in self.active_instruments:
                        await self._subscribe(inst)
                        await asyncio.sleep(0.1)

                await asyncio.sleep(10)
                
            except Exception as e:
                logger.error(f"Subscription Loop Error: {e}")
                await asyncio.sleep(5)

    def _on_ticker_update(self, data: dict):
        """
        Handle Ticker Data.
        """
        inst = data.get("instrument")
        rate_str = data.get("funding_rate_8h_curr") or data.get("funding_rate")
        interval = data.get("funding_interval_hours", 8)
        
        # Store in legacy cache as secondary source
        if inst and rate_str:
             try:
                 rate_val = float(rate_str)
                 # Ticker stream returns percentage (e.g. 0.01 for 0.01%)
                 rate_val /= 100.0
                 
                 self.funding_cache[inst] = {
                     "rate": rate_val,
                     "interval": int(interval)
                 }
             except Exception:
                 pass

    def get_funding_rate(self, instrument: str) -> Optional[Dict[str, dict]]:
        """Returns cached funding rate metadata."""
        return self.funding_cache.get(instrument)
