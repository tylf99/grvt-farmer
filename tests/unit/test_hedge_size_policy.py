from unittest.mock import AsyncMock

import pytest

from dnaf.core.execution import ExecutionManager


@pytest.fixture
def manager():
    return ExecutionManager(AsyncMock(), AsyncMock(), AsyncMock(), AsyncMock())


def test_hedge_policy_forces_floor_when_ceil_overhedges_too_much(manager):
    result = manager._resolve_hedge_size(
        exact_size=34.941,
        step=0.1,
        min_size=0.1,
        ref_price=71.7,
    )

    assert result["policy"] == "FLOOR"
    assert result["size"] == 34.9
    assert result["ceil_size"] == 35.0


def test_hedge_policy_allows_ceil_when_it_is_within_tolerance(manager):
    result = manager._resolve_hedge_size(
        exact_size=34.985,
        step=0.1,
        min_size=0.1,
        ref_price=71.7,
    )

    assert result["policy"] == "CEIL"
    assert result["size"] == 35.0


def test_hedge_policy_returns_zero_when_below_min_and_ceil_not_allowed(manager):
    result = manager._resolve_hedge_size(
        exact_size=0.04,
        step=0.1,
        min_size=0.1,
        ref_price=71.7,
    )

    assert result["policy"] == "BELOW_MIN"
    assert result["size"] == 0.0
