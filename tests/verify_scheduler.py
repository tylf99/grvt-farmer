import asyncio
from unittest.mock import AsyncMock, patch
from datetime import datetime
from dnaf.core.scheduler import WeeklyScheduler

async def test_tuesday_logic():
    telegram = AsyncMock()
    scheduler = WeeklyScheduler(telegram)
    
    # Mock datetime to be a Tuesday
    mock_now = datetime(2026, 1, 13) # Jan 13, 2026 is Tuesday
    
    with patch('dnaf.core.scheduler.datetime') as mock_date:
        # Mock datetime.now
        mock_date.now.return_value = mock_now
        
        print("Running scheduler check (Simulating Tuesday)...")
        await scheduler.check_reminders()
        
        telegram.alert_tuesday_reset.assert_called_once()
        print("Success: Reminder sent on Tuesday mock!")
        
        # Test idempotency (shouldn't send again same day)
        await scheduler.check_reminders()
        telegram.alert_tuesday_reset.assert_called_once() # still once
        print("Success: Reminder not duplicated same day!")

if __name__ == "__main__":
    asyncio.run(test_tuesday_logic())
