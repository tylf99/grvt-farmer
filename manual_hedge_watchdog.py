import asyncio
from decimal import Decimal, ROUND_DOWN
import json
import logging
from typing import TYPE_CHECKING, Any, Dict, Optional

from dnaf.storage.db import TradeLogger

if TYPE_CHECKING:
    from dnaf.auth.extended import ExtendedAuth
    from dnaf.auth.grvt import GRVTAuth
    from dnaf.connectors.extended_client import ExtendedClient
    from dnaf.connectors.grvt_client import GRVTClient


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger("ManualHedgeWatchdog")


class ManualHedgeWatchdog:
    """
    Watches GRVT private fills and hedges manual GRVT fills on Extended.

    Safety model:
    - Bot-originated fills are ignored via the existing PRECLAIM/GRVT ID lock.
    - One GRVT fill results in at most one hedge attempt.
    - Manual fills are serialized through a single hedge lock to avoid overlap.
    """

    def __init__(self, env: str = "testnet"):
        self.env = env
        self.grvt_auth: Optional["GRVTAuth"] = None
        self.ext_auth: Optional["ExtendedAuth"] = None
        self.storage = TradeLogger()

        self.grvt: Optional["GRVTClient"] = None
        self.ext: Optional["ExtendedClient"] = None

        self.running = False
        self._inflight_fill_ids: set[str] = set()
        self._hedge_lock = asyncio.Lock()

    async def _ensure_clients(self):
        from dnaf.auth.extended import ExtendedAuth
        from dnaf.auth.grvt import GRVTAuth
        from dnaf.connectors.extended_client import ExtendedClient
        from dnaf.connectors.grvt_client import GRVTClient

        if self.grvt_auth is None:
            self.grvt_auth = GRVTAuth(env=self.env)
        if self.ext_auth is None:
            self.ext_auth = ExtendedAuth(env=self.env)
        if self.grvt is None:
            self.grvt = GRVTClient(self.grvt_auth)
        if self.ext is None:
            self.ext = ExtendedClient(self.ext_auth)

    async def start(self):
        logger.info("🛡️ Manual Hedge Watchdog starting in ACTIVE mode.")
        self.running = True
        await self.storage.init_db()
        await self._ensure_clients()
        await self._run_loop()

    async def _run_loop(self):
        assert self.grvt is not None

        while self.running:
            try:
                authed = await self.grvt.ensure_stream_auth()
                if not authed:
                    raise RuntimeError("GRVT private websocket auth unavailable")

                connected = await self.grvt.stream_manager.start_private()
                if not connected:
                    raise RuntimeError("GRVT private websocket channel failed to connect")

                await self.grvt.stream_manager.ws_client.subscribe(
                    "fill",
                    self._on_fill_message,
                )

                logger.info("✅ Watchdog connected and listening for GRVT fills.")

                while self.running:
                    await asyncio.sleep(1)

            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error(f"Watchdog Loop Error: {exc}")
                await asyncio.sleep(5)

    @staticmethod
    def _to_float(value: Any, default: float = 0.0) -> float:
        try:
            if value is None or value == "":
                return default
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _normalize_side(raw_side: Any, is_buyer: Any) -> str:
        side = str(raw_side or "").upper()
        if side in {"BUY", "SELL"}:
            return side
        if isinstance(is_buyer, bool):
            return "BUY" if is_buyer else "SELL"
        if str(is_buyer).lower() in {"true", "1"}:
            return "BUY"
        if str(is_buyer).lower() in {"false", "0"}:
            return "SELL"
        return side or "UNKNOWN"

    def _extract_fill_payload(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        data = msg.get("data") or msg.get("feed") or msg
        if not isinstance(data, dict):
            return None

        order_id = str(data.get("order_id") or "").strip()
        client_id = str(data.get("client_order_id") or "").strip() or None
        trade_id = str(data.get("trade_id") or data.get("id") or "").strip() or None
        instrument = str(data.get("instrument") or "").strip()
        asset = instrument.split("_")[0] if instrument else ""
        side = self._normalize_side(data.get("side"), data.get("is_buyer"))
        size = self._to_float(data.get("size"))
        price = self._to_float(data.get("price"))

        if not order_id or not asset or side not in {"BUY", "SELL"} or size <= 0:
            return None

        fill_id = trade_id or f"{order_id}:{side}:{size:.12f}:{price:.12f}"
        return {
            "fill_id": fill_id,
            "trade_id": trade_id,
            "order_id": order_id,
            "client_id": client_id,
            "asset": asset,
            "side": side,
            "size": size,
            "price": price,
            "raw": data,
        }

    @staticmethod
    def _load_diagnostics(raw_diagnostics: Any) -> Dict[str, Any]:
        if isinstance(raw_diagnostics, dict):
            return raw_diagnostics
        if isinstance(raw_diagnostics, str) and raw_diagnostics.strip():
            try:
                decoded = json.loads(raw_diagnostics)
                return decoded if isinstance(decoded, dict) else {}
            except json.JSONDecodeError:
                return {}
        return {}

    def _is_bot_originated_trade(self, existing_trade: Optional[Dict[str, Any]]) -> bool:
        if not existing_trade:
            return False
        diagnostics = self._load_diagnostics(existing_trade.get("diagnostics"))
        if diagnostics.get("source") == "manual_watchdog":
            return False
        return True

    async def _quantize_ext_hedge_size(self, market_name: str, requested_size: float) -> Dict[str, float]:
        assert self.ext is not None

        step_size = max(0.0, self._to_float(await self.ext.get_instrument_precision(market_name)))
        min_size = max(0.0, self._to_float(await self.ext.get_instrument_min_size(market_name)))
        hedge_size = requested_size

        if step_size > 0:
            requested_dec = Decimal(str(requested_size))
            step_dec = Decimal(str(step_size))
            hedge_size = float(
                ((requested_dec / step_dec).quantize(Decimal("1"), rounding=ROUND_DOWN) * step_dec)
            )

        if min_size > 0 and hedge_size < min_size:
            hedge_size = 0.0
        if hedge_size > requested_size:
            hedge_size = requested_size

        return {
            "hedge_size": hedge_size,
            "step_size": step_size,
            "min_size": min_size,
        }

    async def _on_fill_message(self, msg: Dict[str, Any]):
        payload = self._extract_fill_payload(msg)
        if payload is None:
            return

        fill_id = payload["fill_id"]
        if fill_id in self._inflight_fill_ids:
            logger.info(f"🧱 Duplicate fill ignored: {fill_id}")
            return

        self._inflight_fill_ids.add(fill_id)

        try:
            logger.info(
                "🔍 Observed GRVT Fill: %s %s %.8f @ %.8f (order=%s fill=%s)",
                payload["asset"],
                payload["side"],
                payload["size"],
                payload["price"],
                payload["order_id"],
                fill_id,
            )

            existing_trade = await self.storage.get_trade_by_grvt_ref(
                payload["order_id"],
                client_id=payload["client_id"],
            )
            if self._is_bot_originated_trade(existing_trade):
                logger.info(f"🛡️ Ignoring bot-originated trade: {payload['order_id']}")
                return

            claimed = await self.storage.claim_manual_fill_processing(
                fill_id=fill_id,
                grvt_order_id=payload["order_id"],
                client_id=payload["client_id"],
            )
            if not claimed:
                logger.info(f"🧱 Already claimed fill ignored: {fill_id}")
                return

            await self._process_manual_fill(payload)
        except Exception as exc:
            logger.error(f"Error processing fill {fill_id}: {exc}")
            await self.storage.finalize_manual_fill_processing(
                fill_id=fill_id,
                state="FAILED",
                notes=f"UNHANDLED_EXCEPTION: {exc}",
            )
        finally:
            self._inflight_fill_ids.discard(fill_id)

    async def _process_manual_fill(self, payload: Dict[str, Any]):
        assert self.ext is not None

        asset = payload["asset"]
        side = payload["side"]
        size = payload["size"]
        price = payload["price"]
        order_id = payload["order_id"]
        client_id = payload["client_id"]
        fill_id = payload["fill_id"]
        hedge_side = "SELL" if side == "BUY" else "BUY"
        ext_market = f"{asset}-USD"

        async with self._hedge_lock:
            logger.warning(
                "🚨 MANUAL FILL DETECTED: %s %s %.8f @ %.8f (order=%s fill=%s)",
                asset,
                side,
                size,
                price,
                order_id,
                fill_id,
            )
            sizing = await self._quantize_ext_hedge_size(ext_market, size)
            hedge_size = sizing["hedge_size"]
            logger.info(
                "💊 Executing manual hedge: %s %s %.8f on EXT (requested=%.8f step=%.8f min=%.8f)",
                asset,
                hedge_side,
                hedge_size,
                size,
                sizing["step_size"],
                sizing["min_size"],
            )

            trade_id = await self.storage.log_trade(
                pair=asset,
                grvt_id=order_id,
                ext_id="HEDGING",
                side=side,
                size=size,
                p_grvt=price,
                p_ext=0.0,
                delta=0.0,
                status="MANUAL_HEDGE_PENDING",
                client_id=client_id,
                diagnostics={
                    "source": "manual_watchdog",
                    "fill_id": fill_id,
                    "trade_id": payload.get("trade_id"),
                    "raw_fill": payload["raw"],
                },
            )
            await self.storage.finalize_manual_fill_processing(
                fill_id=fill_id,
                state="PENDING",
                trade_id=trade_id,
            )

            await self.storage.log_attribution_event(
                trade_id=trade_id,
                pair=asset,
                asset=asset,
                event_type="MANUAL_FILL_DETECTED",
                venue="GRVT",
                metrics={
                    "fill_id": fill_id,
                    "trade_id": payload.get("trade_id"),
                    "order_id": order_id,
                    "client_id": client_id,
                    "side": side,
                    "size": size,
                    "price": price,
                    "ext_market": ext_market,
                    "hedge_size": hedge_size,
                    "step_size": sizing["step_size"],
                    "min_size": sizing["min_size"],
                },
            )

            if hedge_size <= 0:
                reason = "EXT_SIZE_BELOW_MIN"
                diagnostics = {
                    "source": "manual_watchdog",
                    "fill_id": fill_id,
                    "trade_id": payload.get("trade_id"),
                    "grvt_order_id": order_id,
                    "sizing": sizing,
                }
                await self.storage.update_trade_runtime(
                    trade_id,
                    status="MANUAL_HEDGE_PARTIAL",
                    error_message=reason,
                    net_delta=size,
                    diagnostics=diagnostics,
                )
                await self.storage.log_attribution_event(
                    trade_id=trade_id,
                    pair=asset,
                    asset=asset,
                    event_type="MANUAL_HEDGE_RESULT",
                    venue="EXT",
                    metrics={
                        "fill_id": fill_id,
                        "grvt_order_id": order_id,
                        "grvt_side": side,
                        "grvt_price": price,
                        "ext_side": hedge_side,
                        "requested_size": size,
                        "hedge_size": hedge_size,
                        "filled_size": 0.0,
                        "residual_size": size,
                        "success": False,
                        "reason": reason,
                        "diagnostics": diagnostics,
                    },
                )
                await self.storage.finalize_manual_fill_processing(
                    fill_id=fill_id,
                    state="SKIPPED_TOO_SMALL",
                    trade_id=trade_id,
                    notes=reason,
                )
                logger.error(
                    "❌ Manual hedge skipped: %s %s %.8f below EXT minimum",
                    asset,
                    hedge_side,
                    size,
                )
                return

            try:
                result = await self.ext.execute_market_order_smart(
                    ext_market,
                    hedge_side,
                    hedge_size,
                )
            except Exception as exc:
                result = {
                    "success": False,
                    "reason": "WATCHDOG_EXCEPTION",
                    "last_error": str(exc),
                }

            diagnostics = {
                "source": "manual_watchdog",
                "fill_id": fill_id,
                "trade_id": payload.get("trade_id"),
                "grvt_order_id": order_id,
                "sizing": sizing,
                "ext_result": result,
            }

            if result.get("success"):
                ext_order_id = result.get("order_id", "UNKNOWN")
                ext_avg_price = self._to_float(result.get("avg_price"))
                ext_filled = self._to_float(result.get("filled_size"))
                residual = max(0.0, size - ext_filled)
                status = "MANUAL_HEDGE_COMPLETE" if residual <= 1e-9 else "MANUAL_HEDGE_PARTIAL"

                await self.storage.update_trade_runtime(
                    trade_id,
                    status=status,
                    ext_order_id=ext_order_id,
                    price_ext=ext_avg_price,
                    net_delta=residual,
                    diagnostics=diagnostics,
                )
                await self.storage.log_attribution_event(
                    trade_id=trade_id,
                    pair=asset,
                    asset=asset,
                    event_type="MANUAL_HEDGE_RESULT",
                    venue="EXT",
                    metrics={
                        "fill_id": fill_id,
                        "grvt_order_id": order_id,
                        "grvt_side": side,
                        "grvt_price": price,
                        "ext_side": hedge_side,
                        "ext_order_id": ext_order_id,
                        "ext_avg_price": ext_avg_price,
                        "requested_size": size,
                        "hedge_size": hedge_size,
                        "filled_size": ext_filled,
                        "residual_size": residual,
                        "success": True,
                        "diagnostics": result.get("diagnostics"),
                    },
                )
                await self.storage.finalize_manual_fill_processing(
                    fill_id=fill_id,
                    state="COMPLETE" if status == "MANUAL_HEDGE_COMPLETE" else "PARTIAL",
                    trade_id=trade_id,
                    ext_order_id=ext_order_id,
                )
                logger.info(
                    "✅ Manual hedge %s: %s %s %.8f on EXT (order=%s residual=%.8f)",
                    "complete" if status == "MANUAL_HEDGE_COMPLETE" else "partial",
                    asset,
                    hedge_side,
                    ext_filled,
                    ext_order_id,
                    residual,
                )
                return

            reason = str(result.get("reason") or result.get("last_error") or "UNKNOWN")
            ext_order_id = str(result.get("order_id") or "").strip() or None
            await self.storage.update_trade_runtime(
                trade_id,
                status="MANUAL_HEDGE_FAILED",
                error_message=reason,
                diagnostics=diagnostics,
            )
            await self.storage.log_attribution_event(
                trade_id=trade_id,
                pair=asset,
                asset=asset,
                event_type="MANUAL_HEDGE_RESULT",
                venue="EXT",
                metrics={
                    "fill_id": fill_id,
                    "grvt_order_id": order_id,
                    "grvt_side": side,
                    "grvt_price": price,
                    "ext_side": hedge_side,
                    "requested_size": size,
                    "hedge_size": hedge_size,
                    "success": False,
                    "reason": result.get("reason"),
                    "last_error": result.get("last_error"),
                    "diagnostics": result.get("diagnostics"),
                },
            )
            await self.storage.finalize_manual_fill_processing(
                fill_id=fill_id,
                state="FAILED",
                trade_id=trade_id,
                ext_order_id=ext_order_id,
                notes=reason,
            )
            logger.error(
                "❌ Manual hedge failed: %s %s %.8f on EXT | %s",
                asset,
                hedge_side,
                hedge_size,
                reason,
            )


if __name__ == "__main__":
    import os

    async def main():
        env = os.getenv("DNAF_ENV", "testnet")
        watchdog = ManualHedgeWatchdog(env=env)
        await watchdog.start()

    asyncio.run(main())
