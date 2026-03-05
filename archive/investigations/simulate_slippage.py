import asyncio
import logging
import json
from dnaf.config import settings
from dnaf.auth.extended import ExtendedAuth
from dnaf.connectors.extended_client import ExtendedClient
from pysdk import grvt_raw_types as types
from datetime import datetime

# Configure logging to stdout
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("slippage_test")

async def simulate_dynamic_slippage():
    # TEST PARAMETERS
    PAIRS = ["POPCAT-USD", "BERA-USD", "SOL-USD"] # 2 Volatile, 1 Stable
    TEST_SIZES_USD = [1000, 5000, 10000] # Simulate small, medium, large trades
    
    print("\n--- DYNAMIC SLIPPAGE SIMULATION (EXTENDED) ---")
    
    # Init Client
    e_auth = ExtendedAuth(
        api_key=settings.ext_active_api_key,
        stark_key=settings.ext_active_stark,
        vault_id=settings.ext_active_vault,
        env=settings.ENV
    )
    
    ext = ExtendedClient(e_auth)
    
    try:
        # We need access to the ORDER BOOK to calculate depth.
        # The ExtendedClient wrapper might not expose get_orderbook directly.
        # Let's check if sdk_client has it.
        # Usually it's under markets_info.get_orderbook(market_name)
        
        for pair in PAIRS:
            print(f"\nAnalyzing {pair}...")
            try:
                # Fetch fresh order book
                # Correct method found via source inspection: get_orderbook_snapshot(market_name=...)
                ob_resp = await ext.sdk_client.markets_info.get_orderbook_snapshot(market_name=pair)
                if not ob_resp or not ob_resp.data:
                    print(f"  ❌ Failed to fetch orderbook for {pair}")
                    continue
                    
                ob = ob_resp.data
                bids = ob.bid # Correct field: 'bid'
                asks = ob.ask # Correct field: 'ask'
                
                # Get Mid Price
                best_bid = float(bids[0].price) if bids else 0
                best_ask = float(asks[0].price) if asks else 0
                mid_price = (best_bid + best_ask) / 2
                
                print(f"  Top of Book: Bid {best_bid:.6f} | Ask {best_ask:.6f} | Mid {mid_price:.6f}")
                
                # Simulate BUY (Sweeping Asks)
                for size_usd in TEST_SIZES_USD:
                    needed_qty = size_usd / mid_price
                    print(f"  [Scenario: BUY ${size_usd} (~{needed_qty:.2f} units)]")
                    
                    fill_qty = 0.0
                    fill_cost = 0.0
                    max_price_reached = best_ask
                    
                    # Walk the book
                    for level in asks:
                        p = float(level.price)
                        s = float(level.qty)
                        
                        remaining = needed_qty - fill_qty
                        
                        take = min(remaining, s)
                        fill_qty += take
                        fill_cost += take * p
                        max_price_reached = p
                        
                        if fill_qty >= needed_qty * 0.9999: # Close enough
                            break
                            
                    avg_fill_price = fill_cost / fill_qty if fill_qty > 0 else 0
                    
                    # Calculate Dynamic Slippage
                    # = (Avg Fill Price - Best Ask) / Best Ask
                    # Or simpler: (Max Price Reached - Best Ask) / Best Ask (Depth impact)
                    
                    # Slippage Actual: Percentage worse than best ask
                    slippage_avg = ((avg_fill_price - best_ask) / best_ask) * 100
                    slippage_impact = ((max_price_reached - best_ask) / best_ask) * 100
                    
                    print(f"    -> Avg Fill Price: {avg_fill_price:.6f}")
                    print(f"    -> Max Price Hit:  {max_price_reached:.6f}")
                    print(f"    -> Slippage (Avg): {slippage_avg:.4f}%")
                    print(f"    -> Impact (Depth): {slippage_impact:.4f}%")
                    
                    # Dynamic Recommendation
                    recommended_slip = slippage_impact * 1.5 # Safety buffer
                    if recommended_slip < 0.5: recommended_slip = 0.5 # Minimum baseline
                    
                    print(f"    => DYNAMIC CALC: Set Limit Price @ {best_ask * (1 + recommended_slip/100):.6f} (Slippage: {recommended_slip:.2f}%)")

            except Exception as e:
                print(f"  ❌ Error analyzing {pair}: {e}")
                
    except Exception as e:
        print(f"Global Error: {e}")
    finally:
        await ext.close()

if __name__ == "__main__":
    asyncio.run(simulate_dynamic_slippage())
