from dnaf.core.sentinel import LiquidationSentinel

def test_grvt_health_ok():
    sentinel = LiquidationSentinel(threshold_percent=10.0)
    summary = {
        "total_equity": "1000",
        "maintenance_margin": "800"
    }
    # Distance = (1000-800)/1000 = 20% > 10%
    assert sentinel.check_grvt_health(summary) is True

def test_grvt_health_warning():
    sentinel = LiquidationSentinel(threshold_percent=10.0)
    summary = {
        "total_equity": "1000",
        "maintenance_margin": "950"
    }
    # Distance = (1000-950)/1000 = 5% < 10%
    assert sentinel.check_grvt_health(summary) is False

def test_extended_health_ok():
    sentinel = LiquidationSentinel(threshold_percent=10.0)
    position = {
        "symbol": "BTC-PERP",
        "mark_price": "50000",
        "liquidation_price": "40000"
    }
    # Distance = 10000/50000 = 20%
    assert sentinel.check_extended_health(position) is True
