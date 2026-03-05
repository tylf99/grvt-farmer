
import asyncio
from unittest.mock import MagicMock, AsyncMock

async def test_logic():
    # Mocking what happens inside action_refresh_data loop
    try:
        # Simulate None return
        g_rate = None 
        e_rate = "0.001"
        
        # The fix I added:
        if g_rate is None or e_rate is None:
            raise ValueError("Funding rate unavailable (None)")
            
        # The crashing line (should not be reached)
        g_apy = float(g_rate) * 24 * 365 * 100
        print("❌ FAILED: Code proceeded to crash line")
    except ValueError as e:
        print(f"✅ PASSED: Caught expected error: {e}")
    except TypeError as e:
        print(f"❌ FAILED: Crashed with TypeError: {e}")
    except Exception as e:
        print(f"❌ FAILED: Unexpected error: {e}")

if __name__ == "__main__":
    asyncio.run(test_logic())
