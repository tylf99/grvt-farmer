import httpx
import logging
from dnaf.config import settings

logger = logging.getLogger(__name__)

class TelegramAlerts:
    def __init__(self, token: str = settings.TELEGRAM_BOT_TOKEN, chat_id: str = settings.TELEGRAM_CHAT_ID):
        self.token = token
        self.chat_id = chat_id
        self.base_url = f"https://api.telegram.org/bot{self.token}"

    async def _post_message(self, text: str, parse_mode: str | None):
        url = f"{self.base_url}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": text,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode

        async with httpx.AsyncClient() as client:
            return await client.post(url, json=payload)

    async def send_message(self, text: str):
        if not self.token or not self.chat_id:
            logger.warning("Telegram token or chat_id not set. Skipping alert.")
            return False, "Token or Chat ID not set"
        
        try:
            resp = await self._post_message(text, "Markdown")
            if resp.status_code == 400:
                logger.warning(
                    "Telegram rejected Markdown payload; retrying without parse mode: %s",
                    resp.text,
                )
                resp = await self._post_message(text, None)

            resp.raise_for_status()
            return True, resp.json()
        except Exception as e:
            err_msg = f"Failed to send Telegram alert: {e}"
            logger.error(err_msg)
            return False, err_msg

    async def alert_trade(self, trade_data: dict):
        msg = (
            f"🚀 *New DNAF Trade executed!*\n"
            f"Pair: `{trade_data['pair']}`\n"
            f"Side: `{trade_data['side']}`\n"
            f"Size: `{trade_data['size']}`\n"
            f"GRVT Price: `{trade_data['p_grvt']}`\n"
            f"Ext Price: `{trade_data['p_ext']}`\n"
            f"Status: `{trade_data['status']}`"
        )
        await self.send_message(msg)

    async def alert_tuesday_reset(self):
        msg = (
            "🔔 *Tuesday Reset Reminder!*\n\n"
            "Weekly missions have reset. Remember to perform **10 manual UI trades** on GRVT to maximize your points Multiplier! 📈"
        )
        await self.send_message(msg)
