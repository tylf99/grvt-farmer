from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class LiquidationSentinel:
    def __init__(self, threshold_percent: float = 10.0):
        self.threshold_percent = threshold_percent

    def check_grvt_health(self, account_summary: Dict[str, Any]) -> bool:
        """
        Checks if GRVT account is close to liquidation.
        GRVT summary typically includes:
        - maintenance_margin
        - total_equity
        - margin_usage (calculated)
        """
        equity = float(account_summary.get("total_equity", 0))
        m_margin = float(account_summary.get("maintenance_margin", 0))
        
        if equity <= 0:
            return False
            
        # Distance to liquidation as percentage of equity
        # (Equity - Maintenance Margin) / Equity
        distance = ((equity - m_margin) / equity) * 100
        
        if distance < self.threshold_percent:
            logger.warning(f"GRVT Liquidation Warning! Distance: {distance:.2f}% (Threshold: {self.threshold_percent}%)")
            return False
        return True

    def check_extended_health(self, position: Dict[str, Any]) -> bool:
        """
        Extended DEX might provide liq_price per position.
        """
        liq_price = float(position.get("liquidation_price", 0))
        mark_price = float(position.get("mark_price", 0))
        
        if liq_price == 0 or mark_price == 0:
            return True
            
        distance = abs(mark_price - liq_price) / mark_price * 100
        
        if distance < self.threshold_percent:
            logger.warning(f"Extended Liquidation Warning for {position.get('symbol')}! Distance: {distance:.2f}%")
            return False
        return True
