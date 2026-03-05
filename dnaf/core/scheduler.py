import logging
import asyncio
from datetime import datetime, timezone
from dnaf.alerts.telegram import TelegramAlerts

logger = logging.getLogger(__name__)

class WeeklyScheduler:
    def __init__(self, telegram: TelegramAlerts):
        self.telegram = telegram
        self.last_reminder_date = None

    async def check_reminders(self):
        """
        Feature 12: Tuesday Reset
        Checks if it is Tuesday and sends a reminder if not already sent.
        """
        now = datetime.now(timezone.utc)
        today_str = now.strftime("%Y-%m-%d")
        
        # Tuesday is weekday 1 (Monday is 0)
        if now.weekday() == 1:
            if self.last_reminder_date != today_str:
                logger.info("Tuesday detected. Sending weekly reset reminder...")
                await self.telegram.alert_tuesday_reset()
                self.last_reminder_date = today_str
            else:
                logger.debug("Tuesday reminder already sent for today.")
        else:
            logger.debug(f"Not Tuesday (Weekday {now.weekday()}). Skipping reminder.")
