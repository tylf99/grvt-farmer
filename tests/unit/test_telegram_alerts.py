import asyncio
from unittest.mock import AsyncMock

from dnaf.alerts.telegram import TelegramAlerts


class _Response:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {"ok": True}
        self.text = text

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"http {self.status_code}")

    def json(self):
        return self._payload


def test_send_message_falls_back_to_plain_text_after_markdown_400():
    async def run_test():
        alerts = TelegramAlerts(token="token", chat_id="chat")
        markdown_fail = _Response(400, text="can't parse entities")
        plain_success = _Response(200, payload={"ok": True, "result": {"message_id": 1}})
        alerts._post_message = AsyncMock(side_effect=[markdown_fail, plain_success])

        ok, payload = await alerts.send_message("bad * markdown <t:1:R>")

        assert ok is True
        assert payload["ok"] is True
        assert alerts._post_message.await_count == 2
        first_call = alerts._post_message.await_args_list[0].args
        second_call = alerts._post_message.await_args_list[1].args
        assert first_call == ("bad * markdown <t:1:R>", "Markdown")
        assert second_call == ("bad * markdown <t:1:R>", None)

    asyncio.run(run_test())
